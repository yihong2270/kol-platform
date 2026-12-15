/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const SIZES = [
    { key: "nano", label: "Under 10K" },
    { key: "micro", label: "10K to 100K" },
    { key: "mid", label: "100K to 500K" },
    { key: "macro", label: "500K and up" },
];
const SORTS = [
    { key: "fit", label: "Best fit for the brief", campaignOnly: true },
    { key: "followers", label: "Most followers" },
    { key: "views", label: "Highest median views" },
    { key: "engagement", label: "Highest engagement" },
    { key: "value", label: "Most views per ringgit" },
    { key: "rate", label: "Lowest rate" },
];

/**
 * Explore: search and compare the roster, look at one KOL in depth, and build a campaign shortlist.
 * Opened from the menu (whole roster) or from a campaign ("Find KOLs for this brief": ranked for that brief).
 */
export class KolExplore extends Component {
    static template = "ittify_kol.Explore";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        const params = this.props.action?.params || {};
        this.sizes = SIZES;
        this.state = useState({
            options: null,
            campaignId: params.campaign_id || false,
            filters: { q: "", platforms: [], niches: [], languages: [], size: "", stage: "", reliable: false, sort: "" },
            rows: [],
            total: 0,
            selected: [],
            detail: null,
            loading: true,
        });
        this.searchTimer = null;
        onWillStart(async () => {
            this.state.options = await this.orm.call("kol.explore", "options", [this.state.campaignId]);
            const campaign = this.state.options.campaign;
            if (campaign) {
                // Start from the brief: its platforms and languages are firm requirements.
                this.state.filters.platforms = [...campaign.platforms];
                this.state.filters.languages = [...campaign.languages];
            }
            await this.load();
        });
    }

    get sorts() {
        return SORTS.filter((s) => !s.campaignOnly || this.state.campaignId);
    }

    get campaign() {
        return this.state.options.campaign;
    }

    get targetCampaign() {
        return this.campaign || this.state.options.campaigns.find((c) => c.id === this.state.campaignId);
    }

    get hasFilters() {
        const f = this.state.filters;
        return Boolean(f.q || f.platforms.length || f.niches.length || f.languages.length || f.size || f.stage || f.reliable);
    }

    async load() {
        this.state.loading = true;
        const result = await this.orm.call("kol.explore", "search_kols", [this.state.filters, this.state.campaignId]);
        this.state.rows = result.rows;
        this.state.total = result.total;
        this.state.loading = false;
    }

    onSearch(ev) {
        this.state.filters.q = ev.target.value;
        clearTimeout(this.searchTimer);
        this.searchTimer = setTimeout(() => this.load(), 250);
    }

    toggle(list, value) {
        const values = this.state.filters[list];
        const at = values.indexOf(value);
        at === -1 ? values.push(value) : values.splice(at, 1);
        this.load();
    }

    setSize(key) {
        this.state.filters.size = this.state.filters.size === key ? "" : key;
        this.load();
    }

    setSort(ev) {
        this.state.filters.sort = ev.target.value;
        this.load();
    }

    setStage(key) {
        this.state.filters.stage = this.state.filters.stage === key ? "" : key;
        this.load();
    }

    addProspects() {
        this.action.doAction("ittify_kol.action_kol_prospect_wizard", { onClose: () => this.load() });
    }

    toggleReliable() {
        this.state.filters.reliable = !this.state.filters.reliable;
        this.load();
    }

    clearFilters() {
        Object.assign(this.state.filters, { q: "", platforms: [], niches: [], languages: [], size: "", stage: "", reliable: false });
        this.load();
    }

    isSelected(row) {
        return this.state.selected.includes(row.id);
    }

    select(row, ev) {
        ev.stopPropagation();
        const at = this.state.selected.indexOf(row.id);
        at === -1 ? this.state.selected.push(row.id) : this.state.selected.splice(at, 1);
    }

    async openDetail(row) {
        this.state.detail = await this.orm.call("kol.explore", "detail", [row.id, this.state.campaignId]);
    }

    closeDetail() {
        this.state.detail = null;
    }

    openProfile(id) {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "res.partner", res_id: id,
            views: [[false, "form"]], context: { form_view_ref: "ittify_kol.view_partner_kol_form" },
        });
    }

    pickCampaign(ev) {
        this.state.campaignId = Number(ev.target.value) || false;
    }

    async addSelected(ids) {
        const picked = ids || this.state.selected;
        if (!this.state.campaignId || !picked.length) {
            return;
        }
        const result = await this.orm.call("kol.explore", "add_to_campaign", [this.state.campaignId, picked]);
        this.notification.add(`${result.added} added to the shortlist of ${result.campaign}`, { type: "success" });
        this.state.selected = [];
        await this.load();
        if (this.state.detail) {
            await this.openDetail(this.state.detail);
        }
    }

    openCampaign() {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "kol.campaign", res_id: this.state.campaignId, views: [[false, "form"]],
        });
    }

    /** Follower history as an SVG polyline, scaled to its own range so growth is visible. */
    trendPoints(trend) {
        if (!trend || trend.length < 2) {
            return "";
        }
        const values = trend.map((p) => p.followers);
        const low = Math.min(...values);
        const span = Math.max(...values) - low || 1;
        return trend.map((p, i) => `${(i / (trend.length - 1)) * 300},${56 - ((p.followers - low) / span) * 48}`).join(" ");
    }
}

registry.category("actions").add("ittify_kol.explore", KolExplore);
