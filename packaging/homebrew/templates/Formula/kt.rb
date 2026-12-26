class Kt < Formula
  desc "Build and run teams of AI agents in the terminal and as a server"
  homepage "https://terrarium.kohaku-lab.org"
  url "{{kt_url}}"
  sha256 "{{kt_sha256}}"
  license :cannot_represent

  depends_on arch: :arm64
  depends_on :macos

  def install
    libexec.install Dir["*"]
    # the opt folder stays the same when kt is upgraded
    home = opt_libexec
    { "kt" => "", "kt-ui" => "ui", "kt-cli" => "cli", "kt-tui" => "tui", "kt-link" => "link" }.each do |name, command|
      (bin/name).write_env_script home/"python/bin/python3", "-m kohakuterrarium.launcher #{command}",
                                  PYTHONPATH:           home/"bootstrap",
                                  PYTHONNOUSERSITE:     "1",
                                  KT_PYTHON:            home/"python/bin/python3",
                                  KT_BOOTSTRAP_DIR:     home/"bootstrap",
                                  KT_LAUNCHER_TERMINAL: "1"
    end
  end

  def caveats
    <<~EOS
      The first start unpacks KohakuTerrarium into ~/.kohakuterrarium, where your
      sessions and settings are too. Removing kt leaves that folder as it is; run
      kt self-uninstall before it to take away what KT unpacked.

      After an upgrade a KT server that runs in the background stays the old
      version until you restart it, on its page or with:
        kt serve restart
    EOS
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/kt --version")
  end
end
