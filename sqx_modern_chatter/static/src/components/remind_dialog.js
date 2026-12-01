import { Component, proxy, t, useProps } from "@odoo/owl";

import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { formatDate } from "@web/core/l10n/dates";

const { DateTime } = luxon;

/** Asks when to be reminded about a chatter message, then creates the activity. */
export class SqxRemindDialog extends Component {
    static template = "sqx_modern_chatter.RemindDialog";
    static components = { Dialog };
    props = useProps({
        message: t.object(),
        close: t.function(),
    });

    setup() {
        this.state = proxy({ date: "", busy: false });
        const today = DateTime.local().startOf("day");
        this.choices = [
            { id: "tomorrow", label: _t("Tomorrow"), date: today.plus({ days: 1 }) },
            { id: "3days", label: _t("In 3 days"), date: today.plus({ days: 3 }) },
            { id: "nextweek", label: _t("Next week"), date: today.plus({ weeks: 1 }).startOf("week") },
            { id: "nextmonth", label: _t("In a month"), date: today.plus({ months: 1 }) },
        ];
        this.minDate = today.toISODate();
    }

    onDateInput(ev) {
        this.state.date = ev.target.value;
    }

    formatDate(date) {
        return formatDate(date);
    }

    get customDate() {
        const date = DateTime.fromISO(this.state.date);
        return date.isValid ? date : null;
    }

    async remind(date) {
        if (!date || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.message.sqxRemind(date);
            this.props.close();
        } finally {
            this.state.busy = false;
        }
    }
}
