cask "kohakuterrarium" do
  version "{{version}}"
  sha256 "{{dmg_sha256}}"

  url "{{dmg_url}}"
  name "KohakuTerrarium"
  desc "Build and run teams of AI agents"
  homepage "https://terrarium.kohaku-lab.org/"

  auto_updates true
  depends_on arch: :arm64
  depends_on :macos

  app "KohakuTerrarium.app"

  uninstall quit: "com.kohaku.terrarium"

  caveats <<~EOS
    Your sessions and settings are in ~/.kohakuterrarium.
    Removing the app leaves that folder as it is.
  EOS
end
