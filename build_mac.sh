#!/bin/zsh
# Construit « Velora.app » (dossier dist/). À lancer sur un Mac.
cd "$(dirname "$0")"
NG=$(.venv/bin/python -c "import nicegui,os;print(os.path.dirname(nicegui.__file__))")
.venv/bin/pyinstaller main.py --name "Velora" --windowed --noconfirm --clean \
  --icon assets/icon.icns --osx-bundle-identifier fr.lfauvel.mailia \
  --add-data "$NG:nicegui" --add-data "requirements.lock:." --add-data "mailia/locales:mailia/locales" --add-data "mailia/weather_icons:mailia/weather_icons" --add-data "mailia/pet:mailia/pet" \
  --collect-all exchangelib --collect-all webview --collect-all keyring --collect-all mammoth --collect-all openpyxl --collect-all pptx --collect-all pillow_heif --collect-all pypdf --collect-all fpdf --collect-all pdfplumber --collect-all pdfminer --collect-all pypdfium2 --collect-submodules fontTools --hidden-import fontTools.misc.bezierTools --collect-all zeroconf --collect-all segno --collect-all sqlcipher3 --collect-all dns --collect-all pywhispercpp --collect-all sounddevice --collect-all onnx_asr --collect-all onnxruntime --hidden-import LocalAuthentication --collect-submodules mailia \
  --collect-data tzdata --exclude-module orjson
# Numérisation : macOS exige de déclarer l'usage du réseau local et des services Bonjour recherchés (scanners AirScan)
PL="dist/Velora.app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :NSLocalNetworkUsageDescription string Velora cherche les scanners de votre réseau et reçoit les pages photographiées par votre téléphone." "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :NSBonjourServices array" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :NSBonjourServices:0 string _uscan._tcp" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :NSBonjourServices:1 string _uscans._tcp" "$PL" 2>/dev/null
# Dictée vocale : micro (le petit programme natif écoute le micro de la part de Velora) ; sans l'un de ces textes, macOS ferme l'appli à la première écoute
/usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string Velora écoute le micro quand vous dictez un message ; la reconnaissance se fait sur ce Mac." "$PL" 2>/dev/null
# Pièces jointes : enregistrées dans Téléchargements (macOS pose la question une seule fois ; la demande est faite au premier démarrage)
/usr/libexec/PlistBuddy -c "Add :NSDownloadsFolderUsageDescription string Velora enregistre dans Téléchargements les pièces jointes que vous téléchargez." "$PL" 2>/dev/null
# Programme de dictée (Swift, macOS 26 ou plus) : s'il ne peut pas être construit ici, la dictée n'est simplement pas proposée
if swiftc -swift-version 5 -parse-as-library -O -target "$(uname -m)-apple-macos26.0" tools/dictate/velora-dictate.swift -o dist/Velora.app/Contents/MacOS/velora-dictate 2>/tmp/velora-dictate-build.log; then
  echo "→ dictée vocale incluse"
else
  echo "→ dictée vocale non incluse (voir /tmp/velora-dictate-build.log)"
fi
# Apple Intelligence (corriger / reformuler dans la rédaction) : même principe, Swift pour macOS 26 ou plus
if swiftc -swift-version 5 -parse-as-library -O -target "$(uname -m)-apple-macos26.0" tools/write/velora-write.swift -o dist/Velora.app/Contents/MacOS/velora-write 2>/tmp/velora-write-build.log; then
  echo "→ Apple Intelligence (rédaction) incluse"
else
  echo "→ Apple Intelligence (rédaction) non incluse (voir /tmp/velora-write-build.log)"
fi
# Lecture de texte sur une photo (module « Photo vers mail » et autres) : framework Vision d'Apple, sur l'ordinateur, sans IA ; fonctionne sur tout macOS récent
if swiftc -swift-version 5 -O tools/ocr/velora-ocr.swift -o dist/Velora.app/Contents/MacOS/velora-ocr 2>/tmp/velora-ocr-build.log; then
  echo "→ lecture de texte (Vision) incluse"
else
  echo "→ lecture de texte (Vision) non incluse (voir /tmp/velora-ocr-build.log)"
fi
# Images distantes en http:// (logo de signature hébergé sans HTTPS, newsletters) : sans cette exception, la fenêtre macOS les bloque
/usr/libexec/PlistBuddy -c "Add :NSAppTransportSecurity dict" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :NSAppTransportSecurity:NSAllowsArbitraryLoadsInWebContent bool true" "$PL" 2>/dev/null
# Fichiers PDF : Velora apparaît dans « Ouvrir avec » (rang « Alternate » : il ne prend PAS la place d'Aperçu ou de l'application choisie par défaut)
/usr/libexec/PlistBuddy -c "Add :CFBundleDocumentTypes array" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :CFBundleDocumentTypes:0 dict" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :CFBundleDocumentTypes:0:CFBundleTypeName string Document PDF" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :CFBundleDocumentTypes:0:CFBundleTypeRole string Editor" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :CFBundleDocumentTypes:0:LSHandlerRank string Alternate" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes array" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes:0 string com.adobe.pdf" "$PL" 2>/dev/null
# langues de l'appli : sans cela macOS la croit uniquement anglaise et affiche en anglais ses propres menus (clic droit dans un champ : Copy, Paste, Look Up…)
/usr/libexec/PlistBuddy -c "Set :CFBundleDevelopmentRegion fr" "$PL" 2>/dev/null || /usr/libexec/PlistBuddy -c "Add :CFBundleDevelopmentRegion string fr" "$PL" 2>/dev/null
/usr/libexec/PlistBuddy -c "Add :CFBundleLocalizations array" "$PL" 2>/dev/null
n=0; for lang in fr en; do /usr/libexec/PlistBuddy -c "Add :CFBundleLocalizations:$n string $lang" "$PL" 2>/dev/null; n=$((n+1)); done
# Signature : avec CODESIGN_IDENTITY (nom ou empreinte d'un certificat du trousseau), l'identité reste la même d'une version à l'autre et macOS garde les autorisations
# (contrôle de Chrome, micro, réseau local…). Sans elle, signature « ad hoc » : macOS les redemande à chaque mise à jour.
if [ -z "$CODESIGN_IDENTITY" ]; then  # sur ce Mac : le certificat « Velora Release Signing » s'il est dans le trousseau (même identité que les versions publiées : macOS garde ses autorisations d'une construction à l'autre)
  CODESIGN_IDENTITY=$(security find-identity -p codesigning 2>/dev/null | awk '/Velora Release Signing/ {print $2; exit}')
fi
if [ -n "$CODESIGN_IDENTITY" ]; then
  codesign --force --deep --sign "$CODESIGN_IDENTITY" "dist/Velora.app" && echo "→ signée avec $CODESIGN_IDENTITY" || { echo "→ signature impossible avec $CODESIGN_IDENTITY"; exit 1; }
else
  codesign --force --deep --sign - "dist/Velora.app" 2>/dev/null  # la modification du plist invalide la signature ad hoc : on la refait
fi
echo "→ dist/Velora.app"
