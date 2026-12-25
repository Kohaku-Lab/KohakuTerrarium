//! A toast of Windows: it tells of every click and can be taken away by its tag.

use tauri::{AppHandle, Manager};
use windows::core::{Interface, Result, HSTRING};
use windows::Data::Xml::Dom::XmlDocument;
use windows::Foundation::TypedEventHandler;
use windows::UI::Notifications::{
    ToastActivatedEventArgs, ToastNotification, ToastNotificationManager,
};

use super::{choice_script, Action};

const GROUP: &str = "kt";

fn escaped(text: &str) -> String {
    let mut safe = String::with_capacity(text.len());
    for ch in text.chars() {
        match ch {
            '&' => safe.push_str("&amp;"),
            '<' => safe.push_str("&lt;"),
            '>' => safe.push_str("&gt;"),
            '"' => safe.push_str("&quot;"),
            // XML knows no other control characters.
            '\n' | '\t' => safe.push(ch),
            ch if ch.is_control() => {}
            ch => safe.push(ch),
        }
    }
    safe
}

fn xml(title: &str, body: &str, actions: &[Action]) -> String {
    let buttons: String = actions
        .iter()
        .map(|Action { id, label }| {
            let (label, id) = (escaped(label), escaped(id));
            format!(r#"<action content="{label}" arguments="{id}"/>"#)
        })
        .collect();
    format!(
        r#"<toast><visual><binding template="ToastGeneric"><text>{}</text><text>{}</text></binding></visual><actions>{buttons}</actions></toast>"#,
        escaped(title),
        escaped(body)
    )
}

fn put_up(app: &AppHandle, title: &str, body: &str, actions: &[Action], token: &str) -> Result<()> {
    let document = XmlDocument::new()?;
    document.LoadXml(&HSTRING::from(xml(title, body, actions)))?;
    let toast = ToastNotification::CreateToastNotification(&document)?;
    toast.SetTag(&HSTRING::from(token))?;
    toast.SetGroup(&HSTRING::from(GROUP))?;
    let (handle, reply) = (app.clone(), token.to_string());
    toast.Activated(&TypedEventHandler::new(
        move |_, pressed: windows::core::Ref<windows::core::IInspectable>| {
            let button = pressed
                .as_ref()
                .and_then(|args| args.cast::<ToastActivatedEventArgs>().ok())
                .and_then(|args| args.Arguments().ok())
                .map(|id| id.to_string())
                .filter(|id| !id.is_empty());
            crate::window::focus(&handle);
            if let Some(main) = handle.get_webview_window("main") {
                let _ = main.eval(choice_script(&reply, button.as_deref()));
            }
            Ok(())
        },
    ))?;
    let id = HSTRING::from(app.config().identifier.as_str());
    ToastNotificationManager::CreateToastNotifierWithId(&id)?.Show(&toast)
}

pub fn show(app: &AppHandle, title: &str, body: &str, actions: &[Action], token: &str) -> bool {
    put_up(app, title, body, actions, token).is_ok()
}

pub fn hide(app: &AppHandle, token: &str) -> bool {
    let remove = || {
        ToastNotificationManager::History()?.RemoveGroupedTagWithId(
            &HSTRING::from(token),
            &HSTRING::from(GROUP),
            &HSTRING::from(app.config().identifier.as_str()),
        )
    };
    remove().is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_a_creature_wrote_stays_text() {
        let action = Action {
            id: "a\"b".into(),
            label: "<Allow>".into(),
        };
        let made = xml("rm & <go>", "line\n\u{7}two", &[action]);
        let document = XmlDocument::new().unwrap();
        document.LoadXml(&HSTRING::from(made.as_str())).unwrap();
        let words = document.DocumentElement().unwrap().InnerText().unwrap();
        assert_eq!(words.to_string(), "rm & <go>line\ntwo");
        assert!(made.contains("arguments=\"a&quot;b\""));
    }
}
