//! The shell's own updater: the latest stable release by default, the nightly shell manifest when
//! the nightly channel is chosen. A candidate reads that of the candidates until it is a release.

pub mod ahead;

use semver::Version;
use tauri::{AppHandle, Manager};
use tauri_plugin_updater::{Error, Updater, UpdaterExt};

use crate::settings::ShellSettings;

/// Fixed address of the newest nightly's shell manifest.
pub const NIGHTLY_ENDPOINT: &str =
    "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-nightly/shell.json";

/// Fixed address of the shell manifest of the newest candidate, or of its release.
pub const CANDIDATE_ENDPOINT: &str =
    "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-beta/shell.json";

/// The version this build was made from, set at build time. Installers carry only the numeric
/// `X.Y.Z`, so two nightlies share an installer version but differ here (`2.2.1-dev.5`).
pub fn build_version() -> Option<Version> {
    option_env!("KT_SHELL_BUILD").and_then(|text| Version::parse(text).ok())
}

/// Whether `remote` is a later build than `own`.
pub fn is_newer_build(own: &Version, remote: &Version) -> bool {
    remote > own
}

/// The shell manifest that applies instead of the latest stable release's: the nightly one when
/// the channel asks for it, that of the candidates for a candidate. A local build has no identity
/// to compare, so none applies to it.
pub fn followed_endpoint(channel: Option<&str>, own: Option<&Version>) -> Option<&'static str> {
    let own = own?;
    if channel == Some("nightly") {
        return Some(NIGHTLY_ENDPOINT);
    }
    own.pre.starts_with("rc.").then_some(CANDIDATE_ENDPOINT)
}

/// Whether the shell can replace itself: everywhere except a Linux install that is not an
/// AppImage, which its package manager (or a manual download) updates.
pub fn installs_in_place() -> bool {
    can_install_in_place(
        cfg!(target_os = "linux"),
        std::env::var_os("APPIMAGE").is_some(),
    )
}

fn can_install_in_place(linux: bool, appimage: bool) -> bool {
    !linux || appimage
}

/// Whether a newer release is out whose build for this system is still to come, as the macOS
/// one can be for hours.
pub fn not_for_this_system_yet(error: &Error) -> bool {
    matches!(error, Error::TargetNotFound(_) | Error::TargetsNotFound(_))
}

/// The updater for the chosen channel.
pub fn for_app(app: &AppHandle) -> tauri_plugin_updater::Result<Updater> {
    let channel = app.state::<ShellSettings>().get_text("updateChannel");
    let own = build_version();
    let endpoint = followed_endpoint(channel.as_deref(), own.as_ref());
    let (Some(endpoint), Some(own)) = (endpoint, own) else {
        return app.updater();
    };
    let endpoint = endpoint.parse().map_err(Error::UrlParse)?;
    app.updater_builder()
        .endpoints(vec![endpoint])?
        .version_comparator(move |_installed, remote| is_newer_build(&own, &remote.version))
        .build()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn v(text: &str) -> Version {
        Version::parse(text).unwrap()
    }

    #[test]
    fn a_later_nightly_is_newer_and_an_older_or_equal_one_is_not() {
        let own = v("2.2.1-dev.5");
        assert!(is_newer_build(&own, &v("2.2.1-dev.6")));
        assert!(is_newer_build(&own, &v("2.2.1")));
        assert!(is_newer_build(&own, &v("2.3.0-dev.1")));
        assert!(!is_newer_build(&own, &v("2.2.1-dev.5")));
        assert!(!is_newer_build(&own, &v("2.2.1-dev.4")));
        assert!(!is_newer_build(&own, &v("2.2.0")));
    }

    #[test]
    fn a_candidate_is_followed_by_the_nightlies_after_it_the_next_one_and_the_release() {
        let order = [
            "2.2.8-dev.9",
            "3.0.0-rc.1",
            "3.0.0-rc.1.dev.8",
            "3.0.0-rc.1.dev.9",
            "3.0.0-rc.2",
            "3.0.0",
        ];
        for pair in order.windows(2) {
            assert!(is_newer_build(&v(pair[0]), &v(pair[1])), "{pair:?}");
        }
    }

    #[test]
    fn a_known_build_reads_the_manifest_of_its_channel_and_a_candidate_that_of_the_candidates() {
        let (nightly, candidate, release) = (v("2.2.1-dev.5"), v("3.0.0-rc.1"), v("3.0.0"));
        assert_eq!(
            followed_endpoint(Some("nightly"), Some(&nightly)),
            Some(NIGHTLY_ENDPOINT)
        );
        assert_eq!(
            followed_endpoint(Some("nightly"), Some(&candidate)),
            Some(NIGHTLY_ENDPOINT)
        );
        assert_eq!(
            followed_endpoint(Some("stable"), Some(&candidate)),
            Some(CANDIDATE_ENDPOINT)
        );
        assert_eq!(
            followed_endpoint(None, Some(&candidate)),
            Some(CANDIDATE_ENDPOINT)
        );
        for own in [Some(&nightly), Some(&release), None] {
            assert_eq!(followed_endpoint(Some("stable"), own), None);
        }
        assert_eq!(followed_endpoint(Some("nightly"), None), None);
    }

    #[test]
    fn only_an_appimage_replaces_itself_on_linux() {
        assert!(can_install_in_place(false, false));
        assert!(can_install_in_place(true, true));
        assert!(!can_install_in_place(true, false));
    }

    #[test]
    fn a_release_without_this_system_is_no_failed_check() {
        assert!(not_for_this_system_yet(&Error::TargetsNotFound(vec![
            "darwin-aarch64".into()
        ])));
        assert!(!not_for_this_system_yet(&Error::ReleaseNotFound));
    }

    #[test]
    fn the_endpoints_are_valid_addresses() {
        for endpoint in [NIGHTLY_ENDPOINT, CANDIDATE_ENDPOINT] {
            assert!(endpoint.parse::<url::Url>().is_ok());
        }
    }
}
