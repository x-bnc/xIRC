# RPM para Fedora 39+. Instala xIRC en un entorno virtual aislado en /opt/xirc.
# Compilar:  sh scripts/build.sh  &&  rpmbuild -bb packaging/fedora/xirc.spec --define "_sourcedir $PWD"
Name:           xirc
Version:        1.1.0
Release:        1%{?dist}
Summary:        Cliente IRC moderno y multiplataforma
License:        GPL-3.0-or-later
URL:            https://irc.xbnc.org
BuildRequires:  python3 >= 3.10
Requires:       python3 >= 3.10, mesa-libGL, mesa-libEGL, libxkbcommon-x11, fontconfig, xcb-util-cursor
Recommends:     gnome-keyring
%global debug_package %{nil}
%global __brp_mangle_shebangs %{nil}

%description
xIRC es un cliente IRC de escritorio con soporte IRCv3, TLS verificado, SASL,
múltiples redes y una interfaz Qt moderna con temas claro y oscuro.

%install
python3 -m venv %{buildroot}/opt/xirc
%{buildroot}/opt/xirc/bin/python -m pip install --no-cache-dir -r %{_sourcedir}/requirements.txt
%{buildroot}/opt/xirc/bin/python -m pip install --no-cache-dir --no-deps %{_sourcedir}/dist/xirc-%{version}-py3-none-any.whl
for f in %{buildroot}/opt/xirc/bin/*; do
  [ -f "$f" ] && sed -i "1s|^#!.*/python[0-9.]*$|#!/opt/xirc/bin/python3|" "$f" || true
done
sed -i "s|%{buildroot}||g" %{buildroot}/opt/xirc/pyvenv.cfg %{buildroot}/opt/xirc/bin/activate* || true
install -d %{buildroot}%{_bindir} %{buildroot}%{_datadir}/applications
for size in 16 24 32 48 64 128 256 512; do
  install -Dm644 %{_sourcedir}/packaging/icons/xirc-$size.png %{buildroot}%{_datadir}/icons/hicolor/${size}x${size}/apps/xirc.png
done
ln -s /opt/xirc/bin/xirc %{buildroot}%{_bindir}/xirc
install -m644 %{_sourcedir}/packaging/linux/xirc.desktop %{buildroot}%{_datadir}/applications/xirc.desktop

%files
/opt/xirc
%{_bindir}/xirc
%{_datadir}/applications/xirc.desktop
%{_datadir}/icons/hicolor/*/apps/xirc.png

%changelog
* Thu Dec 31 2026 xIRC contributors - 1.1.0-1
- Interfaz más amigable: página de inicio, avisos, diálogo para entrar en canales y preferencias más sencillas

* Fri Dec 18 2026 xIRC contributors - 1.0.0-1
- Primera versión estable
