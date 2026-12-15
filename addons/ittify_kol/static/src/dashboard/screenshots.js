/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/** Shows a submission's screenshots inline, so the reviewer reads them next to the numbers. */
export class KolScreenshots extends Component {
    static template = "ittify_kol.Screenshots";
    static props = { ...standardFieldProps };

    get files() {
        return this.props.record.data[this.props.name].records.map((r) => ({
            id: r.resId,
            name: r.data.name,
            isImage: (r.data.mimetype || "").startsWith("image/"),
        }));
    }
}

registry.category("fields").add("kol_screenshots", {
    component: KolScreenshots,
    supportedTypes: ["many2many"],
    relatedFields: [
        { name: "name", type: "char" },
        { name: "mimetype", type: "char" },
    ],
});

/** 128000 -> 128K. For follower and view counts in lists; the exact number shows on hover. */
export class KolCompact extends Component {
    static template = "ittify_kol.Compact";
    static props = { ...standardFieldProps };

    get value() {
        return this.props.record.data[this.props.name] || 0;
    }

    get text() {
        const v = this.value;
        const trim = (n) => n.replace(/\.0$/, "");
        if (!v) {
            return "";
        }
        if (v >= 1e6) {
            return trim((v / 1e6).toFixed(1)) + "M";
        }
        if (v >= 1e3) {
            return trim((v / 1e3).toFixed(v >= 1e5 ? 0 : 1)) + "K";
        }
        return String(v);
    }
}

registry.category("fields").add("kol_compact", { component: KolCompact, supportedTypes: ["integer", "float"] });
