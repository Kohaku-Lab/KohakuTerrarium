//! Operating-system integrations: staying awake, recent documents, the Explorer context
//! menu, being asked to end, and running from an AppImage.

pub mod explorer;
pub mod image;
pub mod keep_awake;
pub mod recent;
#[cfg(windows)]
pub mod stop;
