"""Listen to the microphone and transcribe with a Whisper model on this computer.

- Continuous microphone recording via sounddevice
- Voice Activity Detection via Silero VAD
- Transcription via OpenAI Whisper (local)

Requires:
    pip install openai-whisper sounddevice numpy torch

Also requires FFmpeg installed on system:
    Windows: choco install ffmpeg
    Linux: apt install ffmpeg
    macOS: brew install ffmpeg
"""

import asyncio
import threading
from dataclasses import dataclass
from queue import Empty, Queue

import numpy as np

try:
    import sounddevice as sd
    import torch
    import whisper
except ImportError as exc:
    raise ImportError(
        f"{exc.name} is missing: pip install openai-whisper sounddevice numpy torch"
    ) from exc

from asr import ASRModule, ASRResult
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

SAMPLE_RATE = 16000


@dataclass
class WhisperConfig:
    """The options of the ``input:`` block.

    Attributes:
        model: Whisper model size ('tiny', 'base', 'small', 'medium', 'large')
        device: 'cuda' or 'cpu'
        language: Language code or 'auto' for auto-detection
        vad_threshold: Silero VAD threshold (0.0-1.0)
        min_speech_ms: Minimum speech duration to process
        min_silence_ms: Silence duration to end utterance
        max_speech_s: Maximum speech duration before forced processing
    """

    model: str = "large-v3"
    device: str = "cuda"
    language: str = "auto"
    vad_threshold: float = 0.5
    min_speech_ms: int = 250
    min_silence_ms: int = 500
    max_speech_s: float = 30.0


class WhisperInput(ASRModule):
    """Transcribe what the microphone hears, one utterance at a time."""

    def __init__(self, **options):
        super().__init__()
        self.whisper_config = WhisperConfig(**options)

        self._whisper_model = None
        self._vad_model = None
        self._device = self.whisper_config.device

        self._transcription_queue: Queue[ASRResult] = Queue()
        self._recording_thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        self._chunk_size = 512  # About 32 ms at 16 kHz, matching Silero input.

    async def _start_listening(self) -> None:
        """Load inference models and start the microphone worker."""
        await asyncio.to_thread(self._load_models)

        logger.info(
            "Starting Whisper ASR",
            model=self.whisper_config.model,
            device=self.whisper_config.device,
        )

        self._stop_event.clear()
        self._recording_thread = threading.Thread(
            target=self._recording_loop,
            daemon=True,
        )
        self._recording_thread.start()

    def _load_models(self) -> None:
        """Load Whisper and prefer Silero VAD when its model is available."""
        try:
            if self._device == "cuda" and not torch.cuda.is_available():
                logger.warning("CUDA not available, falling back to CPU")
                self._device = "cpu"

            logger.info("Loading Whisper model...", model=self.whisper_config.model)
            self._whisper_model = whisper.load_model(
                self.whisper_config.model,
                device=self._device,
            )
            logger.info("Whisper model loaded")

        except Exception as e:
            raise RuntimeError(f"Failed to load Whisper model: {e}") from e

        try:
            self._vad_model, _ = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                force_reload=False,
                onnx=False,
            )
            logger.info("Silero VAD loaded")

        except Exception as e:
            logger.warning(
                "Failed to load Silero VAD, using energy-based VAD", error=str(e)
            )
            self._vad_model = None

    def _recording_loop(self) -> None:
        """Capture and segment microphone audio on the worker thread."""
        # Keep utterance state local because only the recording thread mutates it.
        audio_buffer: list[np.ndarray] = []
        is_speaking = False
        silence_chunks = 0
        speech_chunks = 0

        # Convert duration thresholds once to the stream's fixed chunk units.
        min_silence_chunks = int(
            self.whisper_config.min_silence_ms / (self._chunk_size / SAMPLE_RATE * 1000)
        )
        min_speech_chunks = int(
            self.whisper_config.min_speech_ms / (self._chunk_size / SAMPLE_RATE * 1000)
        )
        max_speech_chunks = int(
            self.whisper_config.max_speech_s * SAMPLE_RATE / self._chunk_size
        )

        logger.info("Whisper ASR ready, listening for speech...")

        try:
            with sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype=np.float32,
                blocksize=self._chunk_size,
            ) as stream:
                while not self._stop_event.is_set():
                    audio_chunk, overflowed = stream.read(self._chunk_size)
                    if overflowed:
                        logger.warning("Audio buffer overflow")

                    audio_chunk = audio_chunk.flatten()

                    has_speech = self._detect_speech(audio_chunk)

                    if has_speech:
                        silence_chunks = 0
                        speech_chunks += 1
                        audio_buffer.append(audio_chunk)

                        if not is_speaking and speech_chunks >= min_speech_chunks:
                            is_speaking = True
                            logger.debug("Speech started")

                    else:
                        if is_speaking:
                            silence_chunks += 1
                            audio_buffer.append(audio_chunk)

                            if silence_chunks >= min_silence_chunks:
                                self._process_audio(audio_buffer)
                                audio_buffer = []
                                is_speaking = False
                                speech_chunks = 0
                                silence_chunks = 0
                                logger.debug("Speech ended")

                    # Bound latency and memory even if no trailing silence arrives.
                    if len(audio_buffer) >= max_speech_chunks:
                        logger.debug("Max speech duration reached, processing...")
                        self._process_audio(audio_buffer)
                        audio_buffer = []
                        is_speaking = False
                        speech_chunks = 0
                        silence_chunks = 0

        except Exception as e:
            logger.error("Recording error", error=str(e))

    def _detect_speech(self, audio_chunk: np.ndarray) -> bool:
        """Classify a chunk with Silero VAD or an energy fallback."""
        if self._vad_model is not None:
            try:
                audio_tensor = torch.from_numpy(audio_chunk)
                speech_prob = self._vad_model(audio_tensor, SAMPLE_RATE).item()
                return speech_prob >= self.whisper_config.vad_threshold
            except Exception as e:
                logger.debug("Silero VAD inference failed", error=str(e), exc_info=True)

        # Energy detection keeps capture usable when Silero inference fails.
        energy = np.sqrt(np.mean(audio_chunk**2))
        return energy > 0.01  # Conservative fixed threshold for the fallback path.

    def _process_audio(self, audio_buffer: list[np.ndarray]) -> None:
        """Transcribe one accumulated utterance and enqueue its result."""
        if not audio_buffer or self._whisper_model is None:
            return

        audio = np.concatenate(audio_buffer)
        seconds = len(audio) / SAMPLE_RATE

        # Whisper requires a fixed 30-second input window.
        audio = whisper.pad_or_trim(audio)

        try:
            language = (
                None
                if self.whisper_config.language == "auto"
                else self.whisper_config.language
            )

            result = self._whisper_model.transcribe(
                audio,
                language=language,
                fp16=(self._device == "cuda"),
            )

            text = result["text"].strip()

            if text:
                logger.info("ASR transcription", text=text)

                asr_result = ASRResult(
                    text=text,
                    language=result.get("language", "unknown"),
                    duration=seconds,
                )
                self._transcription_queue.put(asr_result)
                logger.debug("Transcription complete", text=text[:50])

        except Exception as e:
            logger.error("Transcription error", error=str(e))

    async def _stop_listening(self) -> None:
        """Stop capture, join the worker, and release model memory."""
        self._stop_event.set()

        if self._recording_thread and self._recording_thread.is_alive():
            await asyncio.to_thread(self._recording_thread.join, 2.0)
            self._recording_thread = None

        self._whisper_model = None
        self._vad_model = None

        logger.info("Whisper ASR stopped")

    async def _transcribe(self) -> ASRResult | None:
        """Wait asynchronously for the recording thread's next result."""
        while self._running:
            try:
                result = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self._transcription_queue.get(timeout=0.1),
                )
                return result
            except Empty:
                continue

        return None
