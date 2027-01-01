<template>
  <!-- System message -->
  <ConversationMessage v-if="message.role === 'system'" :message="{ ...message, content: systemText(message, t) }" :render-text="renderSharedText" />

  <CommandResultMessage v-else-if="message.role === 'command_result'" :message="message" />

  <!-- Context cleared banner -->
  <ConversationMessage v-else-if="message.role === 'clear' || message.role === 'stopped'" :message="message" />

  <!-- What happened to the session's file, or to the session on another machine -->
  <ConversationMessage v-else-if="message.role === 'file_note'" v-show="!noteSettled && !isSavingNote(message)" class="room-row--note" :class="{ 'room-row--flash': flashing }" :message="message" :select-branch="(turn, branch) => chat.selectBranch(turn, branch, messageTab)" :answer-again="canRerun && !branchOperationBusy ? answerAgain : null">
    <template v-if="message.note?.kind === 'needs_converter'" #note>
      <GetConverter class="mt-1" :node="chat.machineOfTab?.(messageTab) || ''" :size-mb="message.note.size_mb">
        <template #ready>
          <KButton v-if="canAnswerAgain" size="sm" variant="primary" data-action="answer-again" @click="answerAgain(message.note.turn)">{{ t("converter.again") }}</KButton>
        </template>
      </GetConverter>
    </template>
  </ConversationMessage>

  <ConversationMessage v-else-if="message.role === 'compact'" :message="message" :render-text="renderSharedText" />

  <!-- Background result delivered -->
  <div v-else-if="message.role === 'bg_result'" class="py-0.5 min-w-0">
    <div class="flex items-center gap-2 min-w-0">
      <div class="flex-1 min-w-3 border-t border-iolite/20 dark:border-iolite/25 border-dashed" />
      <span v-if="bgResultLabels.length <= 1" class="kt-text-caption text-iolite dark:text-iolite-light/80 min-w-0 break-words text-center"> <span class="i-carbon-arrow-down-left kt-text-micro mr-0.5" />{{ t(message.kind === "subagent" ? "chat.bgResultSubagent" : "chat.bgResultTool", { label: deliveredName(message.label) }) }} </span>
      <button v-else type="button" data-test="bg-result-toggle" :aria-expanded="!!expandedTools.bgres" class="kt-text-body text-iolite dark:text-iolite-light/80 min-w-0 text-center bg-transparent border-none p-0 cursor-pointer select-none" @click="toggleTool('bgres')">
        <span class="i-carbon-arrow-down-left kt-text-micro mr-0.5" />{{ t("chat.bgResultMany", { count: bgResultLabels.length }) }}
        <span v-for="group in bgResultGroups.shown" :key="group.name" class="ml-1.5 whitespace-nowrap">{{ group.name }} ×{{ group.count }}</span>
        <span v-if="bgResultGroups.more" class="ml-1.5 whitespace-nowrap">+{{ bgResultGroups.more }}</span>
        <span class="i-carbon-chevron-down kt-text-micro ml-1 transition-transform" :class="{ 'rotate-180': expandedTools.bgres }" />
      </button>
      <div class="flex-1 min-w-3 border-t border-iolite/20 dark:border-iolite/25 border-dashed" />
    </div>
    <div v-if="bgResultLabels.length > 1 && expandedTools.bgres" data-test="bg-result-list" class="mt-1 flex flex-wrap justify-center gap-x-2 gap-y-0.5 kt-text-caption font-mono text-iolite/70 dark:text-iolite-light/70">
      <span v-for="(label, index) in bgResultLabels" :key="index" class="break-all">{{ label }}</span>
    </div>
  </div>

  <!-- Messages of other creatures: one, or several taken at one step -->
  <InboundMessages v-else-if="inbound.length" :messages="inbound" :origin="markdownOrigin" />

  <!-- Trigger fired (expandable if has message content) -->
  <div v-else-if="message.role === 'trigger'" class="rounded-lg bg-amber/6 dark:bg-amber/8 border border-amber/15 dark:border-amber/20 overflow-hidden">
    <div :role="message.triggerContent ? 'button' : undefined" :tabindex="message.triggerContent ? 0 : undefined" :aria-expanded="message.triggerContent ? !!expandedTools.trig : undefined" class="flex items-center gap-2 py-1.5 px-3" :class="message.triggerContent ? 'cursor-pointer select-none' : ''" @click="message.triggerContent && toggleTool('trig')" @keydown.enter="message.triggerContent && toggleTool('trig')" @keydown.space.prevent="message.triggerContent && toggleTool('trig')">
      <span v-if="message.fromPage" class="i-carbon-application-web kt-text-body text-amber-shadow dark:text-amber-light shrink-0" />
      <span v-else class="w-1.5 h-1.5 rounded-full bg-amber shrink-0" />
      <span class="kt-text-caption text-amber-shadow dark:text-amber-light flex-1 min-w-0">
        <span v-if="message.fromPage" class="font-semibold">{{ message.content }}</span>
        <template v-else-if="goesOnKey(message.triggerName)">{{ t(goesOnKey(message.triggerName)) }}</template>
        <WakeWords v-else-if="message.why" :why="message.why" />
        <template v-else-if="firedName(t, message)"
          >{{ triggerText.before }}<span class="font-semibold">{{ firedName(t, message) }}</span
          >{{ triggerText.after }}</template
        >
        <template v-else>{{ t("chat.row.triggered") }}</template>
      </span>
      <span v-if="message.triggerContent" class="i-carbon-chevron-down text-amber/50 kt-text-micro transition-transform" :class="{ 'rotate-180': expandedTools.trig }" />
    </div>
    <div v-if="expandedTools.trig && message.triggerContent" ref="triggerEl" class="px-3 py-2 border-t border-amber/10 dark:border-amber/15 kt-text-caption max-h-32 overflow-y-auto">
      <div v-if="message.fromPage || goesOnKey(message.triggerName)" class="whitespace-pre-wrap break-words">{{ message.triggerContent }}</div>
      <MarkdownRenderer v-else :content="message.triggerContent" :origin="markdownOrigin" />
    </div>
    <WholeButton v-if="triggerOverflows && expandedTools.trig" class="px-3 w-full border-t border-amber/10 dark:border-amber/15" @open="openWindow({ title: firedName(t, message) || t('chat.row.triggered'), parts: triggerParts })" />
  </div>

  <!-- User message -->
  <div v-else-if="message.role === 'user'" class="ml-auto group relative" :class="[editing ? 'w-[min(760px,92%)] max-w-[92%]' : 'kt-conversation-row max-w-[80%]', { 'has-actions': hasActions, 'room-row--flash': flashing }]" @pointerenter="showActions" @focusin="showActions">
    <MessageDecorators position="header" :message="messageInfo" />
    <div class="kt-conversation-user-bubble" :class="{ 'opacity-70': message.queued, 'user-message-editing': editing, 'is-sticker': sticker }" @click="onBubbleTap">
      <div v-if="named || message.queued" class="kt-text-caption text-warm-500 mb-1 flex items-center gap-1.5">
        <span v-if="named">{{ askerOf(message, t) }}</span>
        <span v-if="message.queued" class="px-1.5 py-0.5 rounded kt-text-micro font-medium bg-amber/15 text-amber-shadow dark:text-amber-light leading-none">{{ t("chat.row.queued") }}</span>
      </div>
      <AnsweredQuote v-if="quote && !editing" class="mb-1.5" :quote="quote" :tab="messageTab || ''" :jumps="!!goToAnswered" @jump="goToAnswered" />
      <!-- Edit mode -->
      <div v-if="editing" class="message-edit-form flex flex-col gap-2.5" :class="{ 'is-dragging': editDragOver }" v-on="editFormEvents">
        <ReplyBar v-if="editedQuote >= 0" @drop="removeEditAttachment(editedQuote)"><AnsweredQuote :quote="answeredIn(editAttachments[editedQuote].existingPart)" :tab="messageTab || ''" /></ReplyBar>
        <div v-if="editAttachments.length > (editedQuote >= 0 ? 1 : 0)" class="flex flex-wrap gap-2">
          <div v-for="(attachment, idx) in editAttachments" v-show="idx !== editedQuote" :key="attachment.id || attachment.name + ':' + idx" class="message-edit-attachment flex items-center gap-2 px-2.5 py-1 rounded-lg bg-iolite/8 dark:bg-iolite/12 border border-iolite/20 kt-text-caption">
            <span :class="attachment.kind === 'image' ? 'i-carbon-image text-iolite dark:text-iolite-light' : 'i-carbon-document text-aquamarine'" />
            <span class="text-warm-700 dark:text-warm-200 max-w-52 truncate">{{ attachment.name }}</span>
            <input :data-edit-target="String(idx)" type="file" :accept="attachment.kind === 'image' ? 'image/*' : undefined" class="hidden" :disabled="editSaving" @change="(e) => onEditFileChange(e, attachment.kind)" />
            <button class="text-warm-400 hover:text-iolite dark:hover:text-iolite-light" :aria-label="t('chat.replaceAttachment', { name: attachment.name })" :disabled="editSaving" @click="($event) => $event.currentTarget.previousElementSibling?.click()">
              <span class="i-carbon-renew" />
            </button>
            <button class="text-warm-400 hover:text-coral" :aria-label="t('chat.removeAttachment', { name: attachment.name })" :disabled="editSaving" @click="removeEditAttachment(idx)">
              <span class="i-carbon-close" />
            </button>
          </div>
          <GivenNotes :attachments="editAttachments" :chat="chat" :tab="messageTab || ''" />
        </div>
        <p v-if="editTextRestricted" data-testid="edit-text-restricted" class="kt-text-caption text-warm-500">{{ t("chat.editMergedTextDisabled") }}</p>
        <div class="message-edit-input-row flex gap-2 pl-2 pr-3 py-2 rounded-xl bg-warm-50 dark:bg-warm-800 border border-warm-200 dark:border-warm-700 focus-within:border-iolite/40 transition-colors items-end">
          <input ref="editImageInputEl" data-edit-role="add-image" type="file" accept="image/*" multiple class="hidden" @change="(e) => onEditFileChange(e, 'image')" />
          <input ref="editFileInputEl" data-edit-role="add-file" type="file" multiple class="hidden" @change="(e) => onEditFileChange(e, 'file')" />
          <div class="message-edit-attach flex items-center gap-0 shrink-0 mb-0.5">
            <button class="w-10 h-10 sm:w-7 sm:h-7 flex items-center justify-center rounded-md transition-colors shrink-0 text-warm-400 hover:text-aquamarine dark:hover:text-aquamarine hover:bg-aquamarine/10 disabled:opacity-50" :title="t('chat.attachFile')" :aria-label="t('chat.attachFile')" :disabled="editSaving" @click="editFileInputEl?.click()">
              <span class="i-carbon-add kt-text-body sm:kt-text-body" />
            </button>
            <button class="w-10 h-10 sm:w-7 sm:h-7 flex items-center justify-center rounded-md transition-colors shrink-0 text-warm-400 hover:text-iolite dark:hover:text-iolite-light hover:bg-iolite/10 disabled:opacity-50" :title="t('chat.attachImage')" :aria-label="t('chat.attachImage')" :disabled="editSaving" @click="editImageInputEl?.click()">
              <span class="i-carbon-image kt-text-body sm:kt-text-body" />
            </button>
          </div>
          <textarea ref="editTextareaEl" v-model="editText" :aria-label="t('common.edit')" class="message-edit-textarea message-edit-inline" :rows="Math.min(16, Math.max(6, editText.split('\n').length))" :disabled="editSaving" :readonly="editTextRestricted" @keydown.meta.enter="confirmEdit" @keydown.ctrl.enter="confirmEdit" @keydown.esc="cancelEdit" />
        </div>
        <div class="flex flex-wrap items-center gap-2 kt-text-caption">
          <span v-if="awayAt" class="text-warm-500 mr-auto" data-test="edit-away">{{ t("machine.rerunThen", { machine: awayAt }) }}</span>
          <span v-else class="text-warm-400 dark:text-warm-500 mr-auto">{{ t("chat.row.editHint") }}</span>
          <button class="px-2.5 py-1 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-50" :disabled="editSaving" @click="cancelEdit">{{ t("common.cancel") }}</button>
          <button class="px-2.5 py-1 rounded bg-sapphire text-white hover:bg-sapphire-shadow disabled:opacity-60" :aria-label="t('chat.row.saveRerunLabel')" :disabled="!canSaveEdit || branchOperationBusy || !!awayAt" @click="confirmEdit">
            {{ editSaving ? t("chat.row.starting") : t("chat.row.saveRerun") }}
          </button>
        </div>
      </div>
      <div v-else-if="skillTurn" data-test="skill-turn">
        <div class="whitespace-pre-wrap break-words">{{ skillTurn.line }}</div>
        <button type="button" class="mt-1 flex items-center gap-1 kt-text-body text-warm-500 bg-transparent border-none p-0 cursor-pointer" :aria-expanded="!!expandedTools.skill" @click="toggleTool('skill')">
          <span class="i-carbon-chevron-down kt-text-micro transition-transform" :class="{ 'rotate-180': expandedTools.skill }" />
          {{ t("chat.skillInstructions") }}
        </button>
        <div v-if="expandedTools.skill" class="mt-1 max-h-64 overflow-y-auto kt-text-caption">
          <MarkdownRenderer :content="skillTurn.instructions" :breaks="true" :origin="markdownOrigin" />
        </div>
      </div>
      <div v-else-if="givenAnswer" data-test="given-answer">
        <p class="m-0 mb-0.5 kt-text-caption text-warm-500">{{ givenAnswer.title }}</p>
        <div class="whitespace-pre-wrap break-words">→ {{ givenAnswer.text }}</div>
      </div>
      <ConversationMessage v-else :message="own" :render-text="renderSharedText" :render-content-part="renderSharedContentPart" bare />
      <p v-if="editError || branchOperationError" class="mt-1 kt-text-body text-coral-shadow dark:text-coral-light" role="alert">{{ editError || branchOperationError }}</p>
      <p v-else-if="waitingPhaseLabel && ownsBranchOperation" class="mt-1 kt-text-body text-warm-500 flex items-center gap-2" data-testid="branch-waiting-phase">
        <span class="i-carbon-circle-dash animate-spin kt-text-body" />
        <span>{{ waitingPhaseLabel }}</span>
      </p>
    </div>
    <MessageDecorators position="footer" :message="messageInfo" />
    <button v-if="hasActions && !editing" type="button" class="chat-msg-ask sr-only" :aria-label="t('said.message')" :aria-expanded="actionsAsked || !!hasUserGroups" data-test="message-more" @click="actionsAsked = !actionsAsked" />
    <!-- Hover actions for user messages -->
    <div v-if="hasActions && actionsShown && !editing" class="absolute -bottom-5 right-2 flex gap-1 items-center hover-only-action chat-msg-actions chat-msg-actions--right" :class="{ 'is-quiet': !actionsAsked && !hasUserGroups }">
      <!-- Branch navigator on user message: shown only when this turn
           has multiple distinct user contents (i.e. an edit produced
           a sibling branch at this divergence point). -->
      <div v-if="hasUserGroups" class="flex items-center gap-0.5 mr-1 select-none">
        <button class="msg-action-btn" :title="t('chat.row.prevEdit')" :aria-label="t('chat.row.prevUserEdit')" :disabled="branchOperationBusy || !hasPrevUserGroup" :aria-busy="branchOperationBusy" @click="goToPrevUserGroup">
          <span class="i-carbon-chevron-left kt-text-body" />
        </button>
        <span class="kt-text-micro tabular-nums text-warm-500 px-1">{{ message.currentUserGroupIdx + 1 }}/{{ message.userGroupCount }}</span>
        <button class="msg-action-btn" :title="t('chat.row.nextEdit')" :aria-label="t('chat.row.nextUserEdit')" :disabled="branchOperationBusy || !hasNextUserGroup" :aria-busy="branchOperationBusy" @click="goToNextUserGroup">
          <span class="i-carbon-chevron-right kt-text-body" />
        </button>
      </div>
      <button class="msg-action-btn" :title="t(copied ? 'chat.copyDone' : 'chat.copy')" :aria-label="t('chat.copyMessage')" data-test="copy-message" @click="copyMessage">
        <span :class="copied ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" class="kt-text-body" />
      </button>
      <button v-if="canAnswer" class="msg-action-btn" :title="v2t('room.reply')" :aria-label="v2t('room.reply')" data-test="reply-message" @mousedown.prevent @click="answer">
        <span class="i-carbon-reply kt-text-body" />
      </button>
      <button v-if="canRerun && !message.injectedMidTurn" class="msg-action-btn" :title="t('chat.row.edit')" :aria-label="t('chat.row.editLabel')" :disabled="branchOperationBusy" :aria-busy="branchOperationBusy" @click="startEdit">
        <span class="i-carbon-edit kt-text-body" />
      </button>
      <ActionButtons target="message" role="user" :context="actionContext" button-class="msg-action-btn" />
    </div>
  </div>

  <!-- Assistant message (parts-based: ordered text + tools + images).
       A run of non-subagent tool calls and thoughts is one folded line,
       however many they are. Sub-agent parts, text, and images break the run — the batch identity is
       keyed on the first tool's id so streaming new tools into an
       in-progress batch doesn't reshuffle ``expandedTools`` state. -->
  <div v-else-if="message.role === 'error' || (message.role === 'assistant' && message.parts)" class="kt-conversation-row kt-answer-width max-w-[90%] group relative" :class="{ 'has-actions': hasActions, 'room-row--flash': flashing }" @pointerenter="showActions" @focusin="showActions" v-on="talk ? { click: onBubbleTap } : {}">
    <div v-if="message.role === 'error'" class="kt-conversation-banner overflow-hidden" :class="message.stopped ? 'is-stopped' : 'is-error'">
      <NoModelRow v-if="noModel !== null" :reason="noModel" :machine="chat.machineOfTab?.(messageTab) || ''" />
      <RefusedRow v-else-if="refused" :message="message" />
      <div v-else-if="!errorHasMore" class="flex items-baseline gap-2 py-2 px-3" data-test="error-row">
        <span v-if="message.stopped" class="i-carbon-stop-outline kt-text-body shrink-0 self-center" />
        <span v-else class="font-bold kt-text-body">&#x2717;</span>
        <span class="font-semibold kt-text-body shrink-0">{{ errorTitle(t, message) }}</span>
        <span v-if="errorFirstLine" class="ml-auto min-w-0 kt-text-caption font-mono break-words" :class="errorDetailTone">{{ errorFirstLine }}</span>
      </div>
      <div v-else role="button" tabindex="0" :aria-expanded="errorExpanded" class="flex items-center gap-2 py-2 px-3 cursor-pointer select-none" data-test="error-row" @click="errorExpanded = !errorExpanded" @keydown.enter="errorExpanded = !errorExpanded" @keydown.space.prevent="errorExpanded = !errorExpanded">
        <span v-if="message.stopped" class="i-carbon-stop-outline kt-text-body shrink-0 self-center" />
        <span v-else class="font-bold kt-text-body">&#x2717;</span>
        <span class="font-semibold kt-text-body flex-1 shrink-0">{{ errorTitle(t, message) }}</span>
        <span v-if="errorFirstLine" class="kt-text-caption font-mono" :class="[errorDetailTone, message.stopped ? 'min-w-0 break-words' : 'truncate max-w-[60%]']">{{ errorFirstLine }}</span>
        <span class="i-carbon-chevron-down opacity-60 transition-transform kt-text-micro" :class="{ 'rotate-180': errorExpanded }" />
      </div>
      <div v-if="noModel === null && !refused && errorHasMore && errorExpanded" class="px-3 pb-2 kt-text-caption font-mono whitespace-pre-wrap" :class="errorDetailTone">
        {{ errorText }}
      </div>
      <MoreStep v-if="message.stopParts?.more" :message="message" />
    </div>
    <template v-else>
      <MessageDecorators position="header" :message="messageInfo" />
      <div>
        <ConversationMessage :message="message" :render-text="renderSharedText" :render-content-part="renderSharedAssistantPart" bare />
      </div>
      <p v-for="line in outputWaits" :key="line" class="m-0 pt-1 kt-text-caption text-warm-500" data-test="output-waits">{{ line }}</p>
      <MessageDecorators position="footer" :message="messageInfo" />
    </template>
    <button v-if="talk && hasActions" type="button" class="chat-msg-ask sr-only" :aria-label="t('said.message')" :aria-expanded="actionsAsked" @click="actionsAsked = !actionsAsked" />
    <!-- Hover actions -->
    <div v-if="hasActions && actionsShown" class="absolute -bottom-5 left-2 flex gap-1 items-center hover-only-action chat-msg-actions chat-msg-actions--left" :class="{ 'is-quiet': talk && !actionsAsked && !hasAssistantBranches }">
      <!-- Branch navigator on the assistant bubble: shown only when
           the current user-content group has more than one regen
           alternative. Edit-only branching does NOT light this up —
           that's the user-side navigator's job. -->
      <div v-if="hasAssistantBranches" class="flex items-center gap-0.5 mr-1 select-none">
        <button class="msg-action-btn" :title="t('chat.row.prevRegen')" :aria-label="t('chat.row.prevRegen')" :disabled="branchOperationBusy || !hasPrevAssistantBranch" :aria-busy="branchOperationBusy" @click="goToPrevAssistantBranch">
          <span class="i-carbon-chevron-left kt-text-body" />
        </button>
        <span class="kt-text-micro tabular-nums text-warm-500 px-1">{{ message.currentAssistantIdx + 1 }}/{{ message.assistantBranchCount }}</span>
        <button class="msg-action-btn" :title="t('chat.row.nextRegen')" :aria-label="t('chat.row.nextRegen')" :disabled="branchOperationBusy || !hasNextAssistantBranch" :aria-busy="branchOperationBusy" @click="goToNextAssistantBranch">
          <span class="i-carbon-chevron-right kt-text-body" />
        </button>
      </div>
      <button v-if="hasAnswerText" class="msg-action-btn" :title="t(copied ? 'chat.copyDone' : 'chat.copy')" :aria-label="t('chat.copyResponse')" data-test="copy-response" @click="copyAssistantText">
        <span :class="copied ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" class="kt-text-body" />
      </button>
      <ReadButton v-if="hasAnswerText && message.role === 'assistant'" :id="`${chat.$id}/${message.id}`" :text="wholeAnswer" />
      <button v-if="canAnswer && message.role === 'assistant'" class="msg-action-btn" :title="v2t('room.reply')" :aria-label="v2t('room.reply')" data-test="reply-message" @mousedown.prevent @click="answer">
        <span class="i-carbon-reply kt-text-body" />
      </button>
      <!-- Regenerate: opens a new branch of this turn. Always visible
           on assistant messages — the previous duplicate "Retry"
           button was identical and only hid the affordance when an
           interrupt left the turn in a non-"last" state. Hidden when
           the tab's creature cannot mutate history (harness creatures). -->
      <button v-if="canRerun" class="msg-action-btn" :title="t('chat.row.regenerate')" :aria-label="t('chat.row.regenerateLabel')" :disabled="branchOperationBusy" :aria-busy="branchOperationBusy" @click="regenerate">
        <span class="i-carbon-renew kt-text-body" />
      </button>
      <button v-if="canContinueApart" class="msg-action-btn" :title="t('chat.row.apart')" :aria-label="t('chat.row.apart')" :disabled="apart.busy.value" :aria-busy="apart.busy.value" data-test="continue-apart" @click="continueApart">
        <span class="i-carbon-branch kt-text-body" />
      </button>
      <button v-if="canBecomeTwo" class="msg-action-btn" :title="t('budding.fromHere', { name: agentName })" :aria-label="t('budding.fromHere', { name: agentName })" data-test="become-two" @click="becomeTwo">
        <span class="i-carbon-sprout kt-text-body" />
      </button>
      <ActionButtons v-if="message.role === 'assistant'" target="message" role="assistant" :context="actionContext" button-class="msg-action-btn" />
    </div>
  </div>

  <!-- Assistant message (legacy: content + tool_calls) -->
  <ConversationMessage v-else-if="message.role === 'assistant'" :message="message" :render-text="renderSharedText" :render-content-part="renderSharedAssistantPart" />

  <!-- Channel message (group chat style) -->
  <div v-else-if="message.role === 'channel'" class="kt-answer-width max-w-[90%]">
    <div v-if="showSenderHeader" class="flex items-center gap-2 mb-1" :class="{ 'mt-2': !isFirst }">
      <span class="w-5 h-5 rounded-md flex items-center justify-center kt-text-micro font-bold text-white" :style="{ background: `var(--kt-color-${senderGem})` }">
        {{ message.sender.charAt(0).toUpperCase() }}
      </span>
      <span class="kt-text-body font-semibold" :style="{ color: `var(--kg-ink-${senderGem})` }">{{ message.sender }}</span>
      <span class="kt-text-micro text-warm-400">{{ clock }}</span>
    </div>
    <div class="pl-7 text-body">
      <template v-if="message.contentParts?.length">
        <div class="flex flex-col gap-2">
          <template v-for="(part, i) in message.contentParts" :key="i">
            <MarkdownRenderer v-if="part.type === 'text'" :content="part.text || ''" :breaks="true" :origin="markdownOrigin" />
            <MediaImage v-else-if="part.type === 'image_url'" :src="part.image_url?.url" :name="part.meta?.source_name || part.file?.name || ''" :alt="part.meta?.source_name || t('chat.row.generatedImage')" />
            <GivenFile v-else-if="part.type === 'file'" :file="part.file || {}" />
          </template>
        </div>
      </template>
      <MarkdownRenderer v-else :content="message.content" :breaks="true" :origin="markdownOrigin" />
    </div>
  </div>

  <!-- Phase B output-event kinds (ask_text, confirm, selection, progress, notification, card) -->
  <ConversationMessage v-else-if="message.role === 'ui_event'" :message="message" :render-ui-event="renderSharedUIEvent" @reply="onUIEventReply" />

  <!-- Widgets (renderer looked up in the widget registry) -->
  <template v-else-if="message.role === 'widget'">
    <PearlCard v-if="deletedPage" :tab="messageTab" :pearl-id="message.eventId" :title="widgetView.title" />
    <WidgetBlock v-else-if="!canvasPearl && !hasCards" :widget="widgetView" :host="widgetHost" />
    <PearlCard v-else-if="unrecordedVersion" :tab="messageTab" :pearl-id="canvasPearl.pearl_id" :version-id="unrecordedVersion.version_id" />
  </template>

  <PearlCard v-else-if="message.role === 'pearl'" :tab="messageTab" :pearl-id="message.pearlId" :version-id="message.versionId" :kind="message.kind" :title="message.title" :surface="message.surface" :change="message.change" />
</template>

<script setup>
import { computed, h, inject, provide, ref, toRef } from "vue"
import { ElMessage } from "element-plus"

import { askerOf } from "./asker.js"
import { errorText as wholeError, errorTitle, noModelReason } from "@/features/chat/message/refused/messageError.js"
import { useLaterParts } from "./laterParts.js"
import NoModelRow from "@/features/chat/message/refused/NoModelRow.vue"
import MoreStep from "./MoreStep.vue"
import RefusedRow from "@/features/chat/message/refused/RefusedRow.vue"
import { knowsRefusal } from "@/features/chat/message/refused/refusal.js"
import { isSavingNote, isSettled } from "@/features/chat/message/refused/fileNote.js"
import AssistantText from "./AssistantText.vue"
import CommandResultMessage from "@/features/chat/message/CommandResultMessage.vue"
import { systemText } from "@/features/chat/message/folderMoved"
import ConversationMessage from "./ConversationMessage.js"
import InboundMessages from "./InboundMessages.vue"
import { useTalk } from "@/features/chat/message/talk/talk"
import CallMedia from "@/features/chat/tools/CallMedia.vue"
import ToolCallBatch from "@/features/chat/tools/ToolCallBatch.vue"
import { batchProps } from "@/features/chat/tools/chatToolGrouping"
import { useJoinedCalls } from "@/features/chat/tools/joinedCalls"
import ScreenCard from "@/features/chat/tools/screen/ScreenCard.vue"
import { screenCards, useScreenLink } from "@/features/chat/tools/screen/screenLink"
import ToolCallBlock from "@/features/chat/tools/ToolCallBlock.vue"
import { useWhole } from "@/features/chat/whole/useWhole"
import WholeButton from "@/features/chat/whole/WholeButton.vue"
import { useOverflows } from "@/design/dom/useOverflows"
import GivenFile from "@/features/chat/message/given/GivenFile.vue"
import GetConverter from "@/features/converter/GetConverter.vue"
import KButton from "@/design/ActionButton.vue"
import GivenNotes from "@/features/chat/composer/GivenNotes.vue"
import { answerIn } from "@/features/questions/model"
import UIEventBlock from "@/features/chat/message/UIEventBlock.vue"
import PearlCard from "@/features/canvas/cards/PearlCard.vue"
import PointingChip from "@/features/canvas/pointing/PointingChip.vue"
import { isPointing } from "@/features/files/reference/pointing"
import { WakeWords } from "@/features/chat/message/row/lazyWakeWords"
import { usePearlHost } from "@/features/canvas/cards/pearlHost.js"
import WidgetBlock from "@/features/chat/widgets/WidgetBlock.vue"
import { sayToChat } from "@/features/chat/widgets/ktui/live/sayMessage.js"
import { makeWidgetHost } from "@/features/chat/widgets/widgetHost.js"
import { widgetFromMessage } from "@/state/message/widgetModel.js"
import { copyText } from "@/platform/clipboard/clipboard.js"
import { useCodePin } from "@/features/markdown/code/codePin.js"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { MediaImage } from "@/features/markdown/media/MediaPreview.js"
import { isSticker, useStickers } from "@/features/markdown/stickers"
import { BECOME_TWO, CONTINUE_APART, useMessageActions } from "@/features/chat/message/messageActions.js"
import { contentToText, rowPlace, useMessageRowActions } from "@/features/chat/message/useMessageRowActions.js"
import ActionButtons from "@/ext/kinds/actions/ActionButtons.vue"
import ReadButton from "@/features/voice/reading/ReadButton.vue"
import MessageDecorators from "@/ext/kinds/chat/MessageDecorators.vue"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { useCanvasStore } from "@/features/canvas/store/canvas"
import { useChatStore } from "@/features/chat/store/chat"
import { MAX_BANNER_GROUPS, deliveredName, deliveryGroups, deliveryLabels } from "@/features/chat/message/backgroundResult"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"
import { around } from "@/platform/i18n/around"
import { inboundOf } from "@/features/chat/store/inbound/inboundGroups"
import { goesOnKey } from "@/features/chat/store/inbound/inboundMessage"
import { firedName } from "@/features/chat/store/inbound/triggerName"
import AnsweredQuote from "@/features/chat/room/answering/AnsweredQuote.vue"
import ReplyBar from "@/features/chat/room/answering/ReplyBar.vue"
import { useAnswering } from "@/features/chat/room/answering/useAnswering"
import { clockOf } from "@/features/chat/room/rows"
import { answeredIn } from "@/state/message/answered"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { readSkillTurn } from "@/features/chat/message/skillTurn"

const { t, locale } = useI18n()
const v2t = useV2T()

// What the page around the row brings: copying, replies to UI events, the address links belong to.
const hostActions = useMessageActions()
const writeClipboard = hostActions?.writeClipboard || copyText
const markdownOrigin = hostActions?.markdownOrigin ?? null

// Module-scoped so colors are stable across all MessageRow instances.
// If this were declared inside <script setup>, each message would have
// its own cache and the same sender would cycle through colors.
const SENDER_GEMS = ["iolite", "aquamarine", "taaffeite", "amber", "sapphire"]
const _senderColorCache = {}
let _nextColorIdx = 0

function _gemForSender(name) {
  if (!name) return "iolite"
  if (!_senderColorCache[name]) {
    _senderColorCache[name] = SENDER_GEMS[_nextColorIdx % SENDER_GEMS.length]
    _nextColorIdx++
  }
  return _senderColorCache[name]
}

const props = defineProps({
  message: { type: Object, required: true },
  prevMessage: { type: Object, default: null },
  isFirst: { type: Boolean, default: false },
  // Its place in the conversation, or what tells it; null outside of one.
  messageIdx: { type: [Number, Function], default: null },
  isLastAssistant: { type: Boolean, default: false },
  // The buttons of an answer stand once, under its last row.
  endsAnswer: { type: Boolean, default: true },
  tabId: { type: String, default: "" },
})

// A sticker stands alone, without the bubble.
const stickers = useStickers()
const sticker = computed(() => !editing.value && isSticker(stickers, own.value))

const { partsOf, rows: callRows, opened: expandedTools } = useJoinedCalls(() => props.message)
const inbound = computed(() => (props.message.role === "inbound_group" ? props.message.messages : [props.message]).map(inboundOf).filter(Boolean))
const triggerText = computed(() => around(t, "chat.row.triggeredBy"))

const bgResultLabels = computed(() => (props.message.role === "bg_result" ? deliveryLabels(props.message) : []))
const bgResultGroups = computed(() => {
  const groups = props.message.groups || deliveryGroups(bgResultLabels.value)
  return {
    shown: groups.slice(0, MAX_BANNER_GROUPS),
    more: Math.max(groups.length - MAX_BANNER_GROUPS, 0),
  }
})
const errorExpanded = ref(false)

const noModel = computed(() => noModelReason(props.message.content))
const refused = computed(() => knowsRefusal(props.message.refusal))
const errorText = computed(() => (props.message.role === "error" ? wholeError(t, props.message, contentToText(props.message.content), locale.value) : ""))
// The row itself shows a short one-line error whole; only a longer one opens.
const errorDetailTone = computed(() => (props.message.stopped ? "text-amber-shadow dark:text-amber" : "text-coral-shadow dark:text-coral-light/80"))
const errorHasMore = computed(() => errorText.value !== errorFirstLine.value)
const errorFirstLine = computed(() => {
  const firstLine = errorText.value.split("\n")[0]
  const most = props.message.stopped ? 200 : 80
  return firstLine.length > most ? firstLine.slice(0, most) + "…" : firstLine
})

const triggerEl = ref(null)
const triggerOverflows = useOverflows(triggerEl)
const openWindow = useWhole()
const triggerParts = () => [{ name: firedName(t, props.message) || t("chat.row.triggered"), text: props.message.triggerContent, words: !props.message.fromPage }]

function toggleTool(id) {
  expandedTools[id] = !expandedTools[id]
}

// An answer to a question the creature did not wait with reaches it as a message.
const givenAnswer = computed(() => (props.message.role === "user" ? answerIn(props.message.content, t) : null))

function renderSharedText(content, breaks = false, options = null) {
  if (options?.assistant) {
    return h(AssistantText, { answers: true, content, breaks, origin: markdownOrigin, streaming: options.streaming === true, canOpenCanvas: hasCanvas, uiStore: chat, uiAddress: uiAddress.value, onSay: sendUiMessage, onOpenCanvas: openUiInCanvas })
  }
  return h(MarkdownRenderer, { content, breaks, origin: markdownOrigin })
}

function renderSharedTool(tool) {
  return h(ToolCallBlock, {
    tc: tool,
    expanded: !!expandedTools[tool.id],
    onToggle: () => toggleTool(tool.id),
  })
}

const callsOf = (part) => (part.type === "tool" ? [part] : part.type === "tool-batch" ? part.tools : [])
const steps = computed(() => (folded.value ? partsOf(props.message.parts || []).filter((part) => part?.type === "tool") : []))

/** Calls of an answer that reads like talking: one line of words at the first of them, which opens to all. */
function renderFolded(part, calls) {
  if (part.type === "reasoning") return expandedTools.steps ? null : h("span", { hidden: true })
  const line = calls.includes(steps.value[0]) ? h(talk.Steps, { calls: steps.value, open: !!expandedTools.steps, onToggle: () => toggleTool("steps") }) : null
  return h("div", { class: "flex flex-col gap-1.5" }, [line, expandedTools.steps ? renderPart(part, true) : h(CallMedia, { tools: calls })])
}

function renderSharedAssistantPart(part) {
  const calls = callsOf(part)
  const content = folded.value && (calls.length || part.type === "reasoning") ? renderFolded(part, calls) : renderPart(part)
  const cards = calls.length ? screensHere.value.filter((card) => calls.some((call) => call.id === card.id)) : []
  if (!cards.length) return content
  return h("div", { class: "contents" }, [...cards.map((card) => h(ScreenCard, { key: `screen_${card.id}`, place: card.place, kept: card.kept })), content])
}

/** `opens`: a run of several calls is open until the user closes it. */
function renderPart(part, opens = false) {
  if (part.type === "tool") return renderSharedTool(part)
  if (part.type === "tool-batch") return h(ToolCallBatch, batchProps(expandedTools, part, opens))
  return renderSharedContentPart(part)
}

function renderSharedUIEvent(message, reply) {
  const machine = chat.machineOfTab?.(messageTab.value) || ""
  return h(UIEventBlock, { message, awayAt: awayAt.value, machine, onReply: reply })
}

function renderSharedContentPart(part) {
  if (part.type === "image_url") {
    return h(MediaImage, {
      src: part.image_url?.url,
      alt: part.meta?.source_name || t("chat.row.generatedImage"),
      name: part.meta?.source_name || part.file?.name || "",
    })
  }
  if (isPointing(part)) return h(PointingChip, { part, tab: messageTab.value })
  if (part.type === "file") return h(GivenFile, { file: part.file || {} })
  return null
}

const chat = inject("chatStore", null) || useChatStore()
const canvasStore = inject("canvasStore", null) || useCanvasStore()
// The page around the row shows a canvas when it takes code blocks for one.
const hasCanvas = hostActions?.canvas !== false && Boolean(useCodePin())
const messageTab = computed(() => props.tabId || chat.activeTab)
provide("messageTab", messageTab)
const screenLink = useScreenLink()
const talk = useTalk()
/** Whether the calls of this answer are one line of words. */
const folded = computed(() => !!talk?.folds(props.message))
const named = computed(() => !sticker.value && (!talk || !!props.message.writtenBy))
const screensHere = computed(() =>
  screenLink && props.message.parts
    ? callRows.value.flatMap((row) =>
        screenCards(chat.messagesByTab?.[messageTab.value] || [], row, {
          running: !!chat.processingByTab?.[messageTab.value],
          named: screenLink.named,
        }),
      )
    : [],
)
// History-mutating affordances (Edit & rerun, Regenerate) require a creature
// whose backend can edit its conversation history; read-only branch
// navigation below stays visible either way.
const historyEditSupported = computed(() => chat.historyEditSupported?.(messageTab.value) ?? true)
// The machine that the creature of this conversation is on, while that is away: nothing reruns then.
const awayAt = computed(() => chat.machineAwayAt?.(messageTab.value) || "")
// Which machines have not got what this answer passes on by wire.
const outputWaits = computed(() => {
  const without = chat.outputWaitsByRow?.[messageTab.value]?.get(props.message.id) || []
  const machines = without.filter(Boolean)
  const lines = without.includes("") ? [t("machine.teamComes")] : []
  if (machines.length) lines.unshift(t("machine.messageWaits", { machines: listText(machines, locale.value) }))
  return lines
})
const canRerun = computed(() => historyEditSupported.value && !awayAt.value)
const apart = inject(CONTINUE_APART, null)
const canContinueApart = computed(() => Boolean(apart?.offered() && props.message.turnIndex && !messageTab.value?.startsWith("ch:")))
const agentName = computed(() => creatureNameFor(messageTab.value, chat._rootSourceName))
const answerPlace = () => ({ turn: props.message.turnIndex, branch: props.message.branchId, agent: agentName.value })
const continueApart = () => apart.from(answerPlace())
const two = inject(BECOME_TWO, null)
const canBecomeTwo = computed(() => Boolean(two && props.message.turnIndex && !messageTab.value?.startsWith("ch:") && two.offered(agentName.value)))
const becomeTwo = () => two.from({ ...answerPlace(), answer: wholeAnswer().trim() })
const noteSettled = computed(() => isSettled(chat.messagesByTab[messageTab.value], rowPlace(props)))
/** The question the note is about is still the newest one. */
const canAnswerAgain = computed(() => canRerun.value && !branchOperationBusy.value && props.message.note?.turn != null && !(chat.messagesByTab[messageTab.value] || []).slice(rowPlace(props) + 1).some((row) => row.role === "user"))
const answerAgain = (turnIndex) => chat.regenerateLastResponse({ turnIndex, tabId: messageTab.value })
const uiAddress = computed(() => ({ tab: messageTab.value, turn: props.message.turnIndex, branch: props.message.branchId }))

// The answer to a UI event goes through the page around the row, else through the chat store.
function onUIEventReply({ actionId, values }) {
  if (!props.message?.eventId) return
  if (hostActions?.submitReply) {
    hostActions.submitReply(props.message, actionId, values || {})
    return
  }
  if (!chat.submitUIReply(messageTab.value, props.message.eventId, actionId, values || {})) ElMessage.error(t("touch.ask.notSent"))
}

// Widget transport: a renderer's messages and state go to the creature that
// opened the widget, through the chat store.
const widgetView = computed(() => (props.message.role === "widget" ? widgetFromMessage(props.message) : null))
// An app on the canvas is shown by the cards of its versions. The versions an older session
// made without a card of their own share one, for the last of them.
const pearlHost = usePearlHost()
const canvasPearl = computed(() => {
  if (!pearlHost || props.message.role !== "widget" || widgetView.value.surface !== "canvas") return null
  return pearlHost.store.find(pearlHost.creatureOf(messageTab.value), props.message.eventId)
})
const unrecordedVersion = computed(() => canvasPearl.value?.versions.filter((version) => !version.recorded).pop() || null)
// A page the user deleted has nothing to run: its cards say so, or one in its place.
const isDeletedPage = computed(() => !!pearlHost && props.message.role === "widget" && pearlHost.store.isDeleted(pearlHost.creatureOf(messageTab.value), props.message.eventId))
const hasCards = computed(() => isDeletedPage.value && widgetView.value.surface === "canvas" && (chat.messagesByTab?.[messageTab.value] || []).some((one) => one.role === "pearl" && one.pearlId === props.message.eventId))
const deletedPage = computed(() => isDeletedPage.value && !hasCards.value)
const widgetHost = makeWidgetHost({
  store: chat,
  tab: () => messageTab.value,
  eventId: props.message.eventId,
  canvas: hasCanvas ? canvasStore : null,
  extra: {
    origin: markdownOrigin,
    pageErrors: pearlHost?.errorsOf?.(
      () => messageTab.value,
      props.message.eventId,
      () => widgetView.value?.spec?.sha256 || "",
    ),
  },
})

// Inline UI sends use the host's user-message transport when it has one.
function sendUiMessage(text) {
  return sayToChat(chat, text, t, hostActions?.sendText || null)
}

function openUiInCanvas({ source, title }) {
  canvasStore.pinUi?.({ source, title, tab: messageTab.value })
}

const showSenderHeader = computed(() => {
  if (props.message.role !== "channel") return false
  if (!props.prevMessage || props.prevMessage.role !== "channel") return true
  return props.prevMessage.sender !== props.message.sender
})

// Read-only description of this message handed to extension actions and decorators; `text` is read on demand.
const messageInfo = computed(() => {
  const message = props.message
  return {
    id: message.id ?? null,
    role: message.role,
    get text() {
      return message.parts
        ? message.parts
            .filter((part) => part.type === "text" && part.content)
            .map((part) => part.content)
            .join("")
        : contentToText(message.contentParts || message.content)
    },
    turn: message.turnIndex ?? null,
    tab: messageTab.value,
  }
})
// An action on an answer gets the text of the whole answer.
const actionContext = () => {
  const { id, role, turn, tab } = messageInfo.value
  return role === "assistant" ? { id, role, turn, tab, text: wholeAnswer() } : messageInfo.value
}
const skillTurn = computed(() => (props.message.role === "user" ? readSkillTurn(messageInfo.value.text) : null))

const senderGem = computed(() => _gemForSender(props.message.sender))
const clock = computed(() => clockOf(props.message, locale.value))

// ── Message actions (copy / edit / regenerate / branch navigators) ──
const { editing, editText, editAttachments, editTextRestricted, editTextareaEl, editImageInputEl, editFileInputEl, editSaving, editError, editFormEvents, editDragOver, canSaveEdit, branchOperationBusy, branchOperationError, branchOperationPhase, ownsBranchOperation, copied, copyMessage, copyAssistantText, hasAnswerText, wholeAnswer, startEdit, cancelEdit, onEditFileChange, removeEditAttachment, confirmEdit, regenerate, hasUserGroups, hasPrevUserGroup, hasNextUserGroup, goToPrevUserGroup, goToNextUserGroup, hasAssistantBranches, hasPrevAssistantBranch, hasNextAssistantBranch, goToPrevAssistantBranch, goToNextAssistantBranch } = useMessageRowActions({ props, chat, messageTab, writeClipboard, t })

const { quote, own, canAnswer, flashing, answer, goToAnswered } = useAnswering({
  message: toRef(props, "message"),
  tab: messageTab,
  chat,
  place: () => rowPlace(props),
  words: () => skillTurn.value?.line || givenAnswer.value?.text || "",
})
/** Where the quote is among what an edited message carries. */
const editedQuote = computed(() => editAttachments.value.findIndex((one) => answeredIn(one.existingPart)))

// On a touch screen a tap on one's own message shows its buttons, another hides them.
const actionsAsked = ref(false)
const { shown: actionsShown, show: showActions } = useLaterParts()
/** Whether buttons belong below this row, also while they are not drawn yet. */
const hasActions = computed(() => {
  const { role, queued, parts, isResponse } = props.message
  if (role === "user") return !queued && props.messageIdx != null
  return props.endsAnswer && !!(parts?.length || isResponse)
})
function onBubbleTap(event) {
  const busy = event.target.closest("a, button, input, textarea, img, video, [role='button']")
  if (!busy && !editing.value && !String(window.getSelection() || "")) actionsAsked.value = !actionsAsked.value
}

const waitingPhaseLabel = computed(() => {
  if (branchOperationPhase.value === "stopping") return t("chat.phase.stopping")
  return ""
})
</script>

<style scoped src="@/features/chat/room/flash.css"></style>

<style scoped>
.message-edit-textarea {
  width: 100%;
  min-height: 160px;
  max-height: 50vh;
  padding: 0.75rem 0.85rem;
  border-radius: 0.75rem;
  border: 1px solid var(--color-border);
  background: var(--color-card);
  color: var(--color-text);
  font-size: var(--kt-fs-emphasis);
  line-height: 1.6;
  resize: vertical;
  outline: none;
  box-shadow: inset 0 1px 2px rgb(0 0 0 / 0.04);
}

.message-edit-inline {
  min-height: 7rem;
  max-height: 40vh;
  border: none;
  background: transparent;
  padding: 0.25rem 0;
  box-shadow: none;
}

.message-edit-textarea:focus {
  border-color: color-mix(in srgb, var(--kg-mark-iolite) 55%, transparent);
  box-shadow:
    0 0 0 2px color-mix(in srgb, var(--kg-mark-iolite) 12%, transparent),
    inset 0 1px 2px rgb(0 0 0 / 0.04);
}

.message-edit-inline:focus {
  border-color: transparent;
  box-shadow: none;
}

.user-message-editing {
  width: 100%;
}

/* Narrow inline editor. The edit form is its own size container, so the
 * rule keys off the form's ACTUAL width, not the viewport (the Dashboard
 * narrow pane and the Extension webview share this component). Below the
 * width where the actions row starves the textarea, stack the attach
 * actions under a full-width textarea. */
.message-edit-form {
  container-type: inline-size;
}
.message-edit-form.is-dragging .message-edit-input-row {
  outline: 2px solid currentColor;
}

@container (max-width: 280px) {
  .message-edit-input-row {
    flex-direction: column-reverse;
    align-items: stretch;
  }
  .message-edit-attach {
    align-self: flex-start;
    margin-bottom: 0;
  }
}

.msg-action-btn,
:deep(.msg-action-btn) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border-radius: 4px;
  background: var(--color-card);
  border: 1px solid var(--color-border);
  color: var(--color-text-muted);
  cursor: pointer;
  transition:
    background 0.15s,
    color 0.15s,
    border-color 0.15s;
}
.msg-action-btn:hover,
:deep(.msg-action-btn:hover) {
  background: var(--color-card-hover);
  color: var(--color-text);
  border-color: var(--color-border-hover);
}

/* Mobile / touch fallback for the floating action rows.
 *
 * On fine pointers the rows sit ``-bottom-5`` (= -1.25rem) outside
 * the bubble so they only appear on hover and don't take vertical
 * space.  On coarse pointers ``hover-only-action`` is always
 * visible, and that negative offset overlaps the next message —
 * stealing tap targets the user is trying to hit.  Switch to inline
 * flow with a small top margin so the actions sit in their own
 * stacking slot below the bubble without overlap.
 *
 * Specificity: ``hover-only-action`` is the source class for the
 * absolute positioning, but its style sits in the global stylesheet.
 * ``!important`` here is the cleanest seam — anything fancier
 * (e.g. duplicating the rule with a coarse-pointer media query in
 * style.css) would split the layout intent across two files.
 */
@media not (pointer: coarse) {
  .chat-msg-ask {
    display: none;
  }
  /* The icons are masks, which are painted also where nothing of them is seen. */
  .chat-msg-actions button > span {
    visibility: hidden;
    transition: visibility 0.15s;
  }
  .group:hover .chat-msg-actions button > span,
  .group:focus-within .chat-msg-actions button > span {
    visibility: visible;
  }
}
@media (pointer: coarse) {
  .chat-msg-actions {
    flex-wrap: wrap;
    position: static !important;
    bottom: auto !important;
    margin-top: 0.4rem;
  }
  .chat-msg-actions--right {
    justify-content: flex-end;
    width: 100%;
  }
  .chat-msg-actions.is-quiet {
    display: none;
  }
  .chat-msg-actions--left {
    justify-content: flex-start;
    width: 100%;
  }
}
/* An enlarged page on a phone has no room beside six buttons: the arrow to the newest message keeps its own. */
@media (pointer: coarse) and (max-width: 309px) {
  .chat-msg-actions {
    gap: 13px;
    padding-right: 3.25rem;
  }
}
</style>
