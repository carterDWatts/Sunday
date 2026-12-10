"""Archive a clean published main with its exact revision embedded in the app."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from release import export_source, verified_revision, verify_source


def main():
    revision = verified_revision(ROOT)
    private_config = ROOT/'ios/Signing.local.xcconfig'
    if not private_config.is_file():
        raise SystemExit('Configure ios/Signing.local.xcconfig before archiving')
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    destination = ROOT/'runtime/ios-releases'/(stamp+'-'+revision[:12])
    manifest = export_source(ROOT, revision, destination/'source')
    source = destination/'source'
    shutil.copy2(private_config, source/'ios/Signing.local.xcconfig')
    subprocess.run(['xcodegen', 'generate', '--spec', str(source/'ios/project.yml')], check=True)
    verify_source(source, manifest)
    archive = destination/'Sunday.xcarchive'
    subprocess.run(['xcodebuild', '-project', str(source/'ios/Sunday.xcodeproj'), '-scheme', 'Sunday',
                    '-destination', 'generic/platform=iOS', '-archivePath', str(archive),
                    'SUNDAY_SOURCE_REVISION='+revision, '-allowProvisioningUpdates', 'archive'], check=True)
    verify_source(source, manifest)
    app = archive/'Products/Applications/Sunday.app'
    info = plistlib.loads((app/'Info.plist').read_bytes())
    widget = plistlib.loads((app/'PlugIns/SundayWorkoutWidget.appex/Info.plist').read_bytes())
    watch = plistlib.loads((app/'Watch/SundayWatch.app/Info.plist').read_bytes())
    if watch.get('WKCompanionAppBundleIdentifier') != info['CFBundleIdentifier'] or not watch.get('WKApplication'):
        raise RuntimeError('Embedded Watch app does not identify the iPhone companion')
    watch_app = app/'Watch/SundayWatch.app'
    complication = watch_app/'PlugIns/SundayTodayWidget.appex'
    face = plistlib.loads((complication/'Info.plist').read_bytes())
    if face['NSExtension']['NSExtensionPointIdentifier'] != 'com.apple.widgetkit-extension':
        raise RuntimeError('Missing Watch nutrition complication')
    for target in (watch_app, complication):
        signed = plistlib.loads(subprocess.check_output(['codesign', '-d', '--entitlements', ':-', str(target)], stderr=subprocess.DEVNULL))
        if 'group.com.carterwatts.sunday.watch-today' not in signed.get('com.apple.security.application-groups', []):
            raise RuntimeError('Missing shared Watch nutrition entitlement in '+target.name)
    replies = plistlib.loads((app/'PlugIns/SundayReplyService.appex/Info.plist').read_bytes())
    if replies['NSExtension']['NSExtensionPointIdentifier'] != 'com.apple.usernotifications.service' or replies['SundayOrigin'] != info['SundayOrigin']:
        raise RuntimeError('Missing or misconfigured reply notification extension')
    for properties in (info, widget, watch, face, replies):
        if properties.get('SundaySourceRevision') != revision:
            raise RuntimeError('Archive revision is missing or incorrect')
        if any(properties[k] != info[k] for k in ('CFBundleVersion', 'CFBundleShortVersionString')):
            raise RuntimeError('Embedded bundle versions differ')
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    entitlements=plistlib.loads(subprocess.check_output(['codesign','-d','--entitlements',':-',str(app)],stderr=subprocess.DEVNULL))
    if entitlements.get('aps-environment') not in ('development','production'):
        raise RuntimeError('Archive is missing the push notification entitlement')
    record = {'complication_bundle':face['CFBundleIdentifier'],'watch_bundle':watch['CFBundleIdentifier'],'push_environment':entitlements['aps-environment'],'revision': revision, 'version': info['CFBundleShortVersionString'],
              'build': info['CFBundleVersion'], 'archive': str(archive), 'uploaded': False}
    (destination/'release.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record))


if __name__ == '__main__':
    main()
