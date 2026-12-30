# Homebrew cask for xIRC. Fill in sha256 for each release, then submit to a tap:
#   brew tap x-bnc/tap && cp packaging/homebrew/xirc.rb $(brew --repo x-bnc/tap)/Casks/
cask "xirc" do
  version "1.0.0"
  sha256 :no_check # replace with the .dmg SHA-256 of the release

  url "https://github.com/x-bnc/xIRC/releases/download/v#{version}/xIRC-#{version}.dmg"
  name "xIRC"
  desc "Modern IRC client, made for xBNC"
  homepage "https://irc.xbnc.org"

  app "xIRC.app"
  zap trash: ["~/Library/Application Support/xirc", "~/Library/Logs/xirc"]
end
