/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/**
 * The KOL app's home page for campaign staff.
 * Leads with what needs action, then the pipeline, then money and dates.
 */
export class KolDashboard extends Component {
    static template = "ittify_kol.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null });
        this.chartRef = useRef("chart");
        this.chart = null;

        onWillStart(async () => {
            const [data] = await Promise.all([
                this.orm.call("kol.dashboard", "get_data", []),
                loadBundle("web.chartjs_lib"),
            ]);
            this.state.data = data;
        });
        onMounted(() => this.drawChart());
        onWillUnmount(() => this.chart && this.chart.destroy());
    }

    get greeting() {
        const hour = new Date().getHours();
        return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
    }

    get busiestStage() {
        // Closed campaigns pile up for ever, so they don't set the scale.
        return Math.max(1, ...this.state.data.pipeline.filter((s) => s.state !== "done").map((s) => s.count));
    }

    drawChart() {
        const months = this.state.data.months;
        if (!this.chartRef.el || !months.some((m) => m.fees || m.margin)) {
            return;
        }
        const style = getComputedStyle(this.chartRef.el);
        const ink = style.getPropertyValue("--kd-ink").trim() || "#241B2F";
        const hot = style.getPropertyValue("--kd-hot").trim() || "#984E9E";
        this.chart = new Chart(this.chartRef.el, {
            type: "bar",
            data: {
                labels: months.map((m) => m.label),
                datasets: [
                    { label: "KOL fees", data: months.map((m) => m.fees), backgroundColor: ink, borderRadius: 3, maxBarThickness: 34 },
                    { label: "Margin", data: months.map((m) => m.margin), backgroundColor: hot, borderRadius: 3, maxBarThickness: 34 },
                ],
            },
            options: {
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom", align: "start", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true } },
                    tooltip: { mode: "index", intersect: false },
                },
                scales: {
                    x: { stacked: true, grid: { display: false }, border: { display: false } },
                    y: {
                        stacked: true, border: { display: false }, grid: { color: "rgba(36, 27, 47, 0.07)" },
                        ticks: { maxTicksLimit: 5, callback: (v) => (v >= 1000 ? v / 1000 + "k" : v) },
                    },
                },
            },
        });
    }

    async openQueue(queue) {
        const action = await this.orm.call("kol.queue", "action_open", [[queue.id]]);
        this.action.doAction(action);
    }

    openStage(stage) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: stage.label,
            res_model: "kol.campaign",
            views: [[false, "list"], [false, "kanban"], [false, "form"]],
            domain: [["state", "=", stage.state]],
        });
    }

    openRecord(row) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: row.model,
            res_id: row.id,
            views: [[false, "form"]],
        });
    }

    newCampaign() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "New campaign",
            res_model: "kol.campaign",
            views: [[false, "form"]],
        });
    }

    open(xmlId) {
        this.action.doAction(xmlId);
    }
}

registry.category("actions").add("ittify_kol.dashboard", KolDashboard);
