//! What the page reports about sessions needing the user, and how the shell shows it
//! on the tray icon, its tooltip and the taskbar or dock entry.

use serde_json::Value;
#[cfg(windows)]
use tauri::image::Image;
use tauri::window::{ProgressBarState, ProgressBarStatus};
use tauri::{AppHandle, Manager};

use crate::commands::Args;
use crate::tray::{self, Badge};

const FAILED: Badge = Badge::Dot([0xdc, 0x26, 0x26]);
const FINISHED: Badge = Badge::Dot([0x25, 0x63, 0xeb]);
const MAX_COUNT: f64 = 9999.0;
/// How many signs of a tip Windows shows, less a few.
const MAX_TIP: usize = 120;

/// What the page counts: how much waits for the user, and the turns per state.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct Counts {
    pub waiting: u32,
    /// Somebody stands still for one of those that wait.
    pub held: bool,
    pub failed: u32,
    pub running: u32,
    pub finished: u32,
}

/// The taskbar progress state: what needs the user outranks a failure, which outranks plain work.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Progress {
    Idle,
    Running,
    Waiting,
    Failed,
}

#[derive(Debug, PartialEq, Eq)]
pub struct Presentation {
    pub badge: Option<Badge>,
    pub progress: Progress,
    pub tooltip: String,
    pub badge_total: u32,
}

pub fn derive(counts: &Counts) -> Presentation {
    let held = counts.held && counts.waiting > 0;
    let badge = if held {
        Some(Badge::Question)
    } else if counts.failed > 0 {
        Some(FAILED)
    } else if counts.waiting > 0 || counts.finished > 0 {
        Some(FINISHED)
    } else {
        None
    };
    let progress = if held {
        Progress::Waiting
    } else if counts.failed > 0 {
        Progress::Failed
    } else if counts.running > 0 {
        Progress::Running
    } else {
        Progress::Idle
    };
    let parts: Vec<String> = [
        (counts.waiting, "waiting for you"),
        (counts.failed, "failed"),
        (counts.running, "running"),
        (counts.finished, "finished"),
    ]
    .into_iter()
    .filter(|(count, _)| *count > 0)
    .map(|(count, label)| format!("{count} {label}"))
    .collect();
    let tooltip = if parts.is_empty() {
        "KohakuTerrarium".to_string()
    } else {
        format!("KohakuTerrarium - {}", parts.join(", "))
    };
    Presentation {
        badge,
        progress,
        tooltip,
        badge_total: match counts.waiting {
            0 => counts.failed + counts.finished,
            waiting => waiting,
        },
    }
}

/// Counts from the page's `{ waiting, held, failed, running, finished }`; absent keys are zero,
/// and what waits without `held` holds somebody up.
pub fn counts_from(value: &Value) -> Option<Counts> {
    let object = value.as_object()?;
    let count = |key: &str| {
        object
            .get(key)
            .and_then(Value::as_f64)
            .map_or(0, |n| n.clamp(0.0, MAX_COUNT) as u32)
    };
    Some(Counts {
        waiting: count("waiting"),
        held: object.get("held").and_then(Value::as_bool).unwrap_or(true),
        failed: count("failed"),
        running: count("running"),
        finished: count("finished"),
    })
}

/// What the page says of its counts in its own language, for the tip of the tray icon.
pub fn tip_from(value: &Value) -> Option<String> {
    let said = value.get("tip")?.as_str()?;
    let line = said.split_whitespace().collect::<Vec<_>>().join(" ");
    (!line.is_empty()).then(|| line.chars().take(MAX_TIP).collect())
}

fn progress_bar(progress: Progress) -> ProgressBarState {
    let (status, value) = match progress {
        Progress::Idle => (ProgressBarStatus::None, None),
        Progress::Running => (ProgressBarStatus::Indeterminate, None),
        Progress::Waiting => (ProgressBarStatus::Paused, Some(100)),
        Progress::Failed => (ProgressBarStatus::Error, Some(100)),
    };
    ProgressBarState {
        status: Some(status),
        progress: value,
    }
}

/// Show `counts`; the tray icon says `tip`, or the counts in English when the page gave none.
pub fn apply(app: &AppHandle, counts: &Counts, tip: Option<String>) -> bool {
    let shown = derive(counts);
    let tip = tip.unwrap_or(shown.tooltip);
    let indicated = tray::set_indicator(app, shown.badge, &tip);
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.set_progress_bar(progress_bar(shown.progress));
        #[cfg(target_os = "macos")]
        {
            let total = i64::from(shown.badge_total);
            let _ = window.set_badge_count((total > 0).then_some(total));
        }
        #[cfg(windows)]
        {
            let overlay = shown.badge.map(|badge| {
                let mut rgba = vec![0u8; 16 * 16 * 4];
                tray::draw_overlay(&mut rgba, 16, 16, badge);
                Image::new_owned(rgba, 16, 16)
            });
            let _ = window.set_overlay_icon(overlay);
        }
        #[cfg(not(any(target_os = "macos", windows)))]
        let _ = window;
    }
    indicated
}

/// Show the page's `{ waiting, held, failed, running, finished, tip }` on the tray icon and taskbar entry.
#[tauri::command]
pub fn set_attention_state(app: AppHandle, args: Args) -> bool {
    let Some(said) = args.as_ref().and_then(|values| values.first()) else {
        return false;
    };
    counts_from(said).is_some_and(|counts| apply(&app, &counts, tip_from(said)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn counts(waiting: u32, failed: u32, running: u32, finished: u32) -> Counts {
        Counts {
            waiting,
            held: true,
            failed,
            running,
            finished,
        }
    }

    #[test]
    fn nothing_to_show_means_no_badge_no_progress_and_a_plain_tooltip() {
        let shown = derive(&Counts::default());
        assert_eq!(shown.badge, None);
        assert_eq!(shown.progress, Progress::Idle);
        assert_eq!(shown.tooltip, "KohakuTerrarium");
        assert_eq!(shown.badge_total, 0);
    }

    #[test]
    fn waiting_outranks_failed_outranks_finished_for_the_badge() {
        assert_eq!(derive(&counts(0, 0, 0, 3)).badge, Some(FINISHED));
        assert_eq!(derive(&counts(0, 1, 0, 3)).badge, Some(FAILED));
        assert_eq!(derive(&counts(1, 1, 0, 3)).badge, Some(Badge::Question));
        assert_eq!(derive(&counts(2, 0, 0, 0)).badge, Some(Badge::Question));
    }

    #[test]
    fn a_question_nobody_stands_still_for_is_counted_quietly() {
        let open = |waiting, failed| Counts {
            held: false,
            ..counts(waiting, failed, 1, 0)
        };
        let shown = derive(&open(3, 0));
        assert_eq!(shown.badge, Some(FINISHED));
        assert_eq!(shown.progress, Progress::Running);
        assert_eq!(shown.badge_total, 3);
        assert_eq!(derive(&open(3, 1)).badge, Some(FAILED));
    }

    #[test]
    fn running_work_alone_shows_progress_but_no_badge() {
        let shown = derive(&counts(0, 0, 2, 0));
        assert_eq!(shown.badge, None);
        assert_eq!(shown.progress, Progress::Running);
        assert_eq!(shown.badge_total, 0);
    }

    #[test]
    fn the_taskbar_state_follows_the_most_urgent_session() {
        assert_eq!(derive(&counts(0, 0, 5, 1)).progress, Progress::Running);
        assert_eq!(derive(&counts(0, 1, 5, 1)).progress, Progress::Failed);
        assert_eq!(derive(&counts(1, 1, 5, 1)).progress, Progress::Waiting);
        assert_eq!(derive(&counts(0, 0, 0, 4)).progress, Progress::Idle);
    }

    #[test]
    fn the_tooltip_lists_each_state_in_urgency_order() {
        let shown = derive(&counts(2, 1, 3, 4));
        assert_eq!(
            shown.tooltip,
            "KohakuTerrarium - 2 waiting for you, 1 failed, 3 running, 4 finished"
        );
        assert_eq!(
            derive(&counts(0, 0, 0, 4)).tooltip,
            "KohakuTerrarium - 4 finished"
        );
        assert_eq!(shown.badge_total, 2);
    }

    #[test]
    fn the_page_says_the_tip_in_its_own_language() {
        let said = |tip: Value| tip_from(&json!({ "waiting": 2, "tip": tip }));
        assert_eq!(
            said(json!("KT - 2 件等你決定\n")).unwrap(),
            "KT - 2 件等你決定"
        );
        assert_eq!(
            said(json!("字".repeat(300))).unwrap().chars().count(),
            MAX_TIP
        );
        assert_eq!(said(json!("  ")), None);
        assert_eq!(said(json!(3)), None);
        assert_eq!(tip_from(&json!({ "waiting": 2 })), None);
    }

    #[test]
    fn page_counts_are_clamped_and_missing_keys_are_zero() {
        let parsed = counts_from(&json!({ "waiting": 2, "running": 1e9, "failed": -4 })).unwrap();
        assert_eq!(parsed, counts(2, 0, 9999, 0));
        assert_eq!(counts_from(&json!({})), Some(counts(0, 0, 0, 0)));
        let open = counts_from(&json!({ "waiting": 1, "held": false })).unwrap();
        assert!(!open.held);
        assert_eq!(counts_from(&json!([1, 2])), None);
        assert_eq!(counts_from(&Value::Null), None);
        let junk = counts_from(&json!({ "waiting": "many", "finished": null })).unwrap();
        assert_eq!(junk, counts(0, 0, 0, 0));
    }

    #[test]
    fn each_progress_state_maps_to_a_distinct_taskbar_status() {
        let status = |p| progress_bar(p).status.unwrap();
        assert!(matches!(status(Progress::Idle), ProgressBarStatus::None));
        assert!(matches!(
            status(Progress::Running),
            ProgressBarStatus::Indeterminate
        ));
        assert!(matches!(
            status(Progress::Waiting),
            ProgressBarStatus::Paused
        ));
        assert!(matches!(status(Progress::Failed), ProgressBarStatus::Error));
        assert_eq!(progress_bar(Progress::Failed).progress, Some(100));
        assert_eq!(progress_bar(Progress::Running).progress, None);
    }
}
