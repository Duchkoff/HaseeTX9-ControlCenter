# Arch Linux / AUR recipe for the standalone app.
#   makepkg -si
pkgname=haseetx9-controlcenter
pkgver=1.7.0
pkgrel=1
pkgdesc="Hasee TX9 Control Center: keyboard backlight, effects and per-fan control for the Hasee TX9 (Clevo/TUXEDO)"
arch=('any')
url="https://github.com/Duchkoff/HaseeTX9-ControlCenter"
license=('MIT')
depends=('python' 'python-gobject' 'python-cairo' 'gtk4' 'libadwaita' 'polkit' 'dkms')
makedepends=()
conflicts=('hassetx9-controlcenter')
replaces=('hassetx9-controlcenter')
provides=('hassetx9-controlcenter')
install=haseetx9-controlcenter.install
source=("$pkgname::git+https://github.com/Duchkoff/HaseeTX9-ControlCenter.git#tag=v$pkgver")
sha256sums=('SKIP')

package() {
  cd "$srcdir/$pkgname"

  install -Dm755 haseetx9-controlcenter "$pkgdir/usr/bin/haseetx9-controlcenter"
  install -d "$pkgdir/usr/lib/haseetx9-cc"
  cp -a haseetx9_cc driver "$pkgdir/usr/lib/haseetx9-cc/"

  install -Dm644 dev.haseetx9.ControlCenter.desktop \
    "$pkgdir/usr/share/applications/dev.haseetx9.ControlCenter.desktop"
  install -Dm644 icons/haseetx9-controlcenter.svg \
    "$pkgdir/usr/share/icons/hicolor/scalable/apps/haseetx9-controlcenter.svg"
  install -Dm644 haseetx9-controlcenter.service \
    "$pkgdir/usr/lib/systemd/user/haseetx9-controlcenter.service"
  for size in 48 64 128 256 512; do
    install -Dm644 "icons/png/haseetx9-controlcenter-$size.png" \
      "$pkgdir/usr/share/icons/hicolor/${size}x${size}/apps/haseetx9-controlcenter.png"
  done
  install -Dm644 README.md "$pkgdir/usr/share/doc/$pkgname/README.md"
  install -Dm644 CHANGELOG.md "$pkgdir/usr/share/doc/$pkgname/CHANGELOG.md"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
