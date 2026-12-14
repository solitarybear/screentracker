// ScreenTracker Window Info - GNOME Shell 45+ extension.
//
// Exposes the focused window (and the list of open windows) on the session
// bus at org.gnome.Shell /org/screentracker/WindowInfo so that the
// ScreenTracker daemon can work on Wayland.

import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const IFACE_XML = `
<node>
  <interface name="org.screentracker.WindowInfo">
    <method name="GetFocused">
      <arg type="s" direction="out" name="json"/>
    </method>
    <method name="ListWindows">
      <arg type="s" direction="out" name="json"/>
    </method>
    <property name="Version" type="u" access="read"/>
  </interface>
</node>`;

function describe(win) {
    if (!win)
        return null;
    const tracker = Shell.WindowTracker.get_default();
    const app = tracker.get_window_app(win);
    return {
        app: app ? app.get_name() : '',
        app_id: app ? (app.get_id() || '') : '',
        wm_class: win.get_wm_class() || '',
        title: win.get_title() || '',
        pid: win.get_pid(),
    };
}

class WindowInfoService {
    get Version() {
        return 1;
    }

    GetFocused() {
        try {
            return JSON.stringify(describe(global.display.get_focus_window()) || {});
        } catch (e) {
            return '{}';
        }
    }

    ListWindows() {
        try {
            const wins = global.get_window_actors()
                .map(a => a.get_meta_window())
                .filter(w => w && !w.is_skip_taskbar());
            return JSON.stringify(wins.map(describe));
        } catch (e) {
            return '[]';
        }
    }
}

export default class ScreenTrackerExtension extends Extension {
    enable() {
        this._service = new WindowInfoService();
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE_XML, this._service);
        this._dbus.export(Gio.DBus.session, '/org/screentracker/WindowInfo');
    }

    disable() {
        if (this._dbus) {
            this._dbus.flush();
            this._dbus.unexport();
            this._dbus = null;
        }
        this._service = null;
    }
}
