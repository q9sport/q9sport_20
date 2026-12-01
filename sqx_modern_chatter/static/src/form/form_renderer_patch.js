import { proxy } from "@odoo/owl";

import { SIZES } from "@web/core/ui/ui_utils";
import { patch } from "@web/core/utils/patch";
import { FormRenderer } from "@web/views/form/form_renderer";

import { sqxChatterPrefs, sqxCollapsedRecords, sqxIsCollapsed } from "../core/preferences";

// Loaded after the mail patch that defines mailLayout.
import "@mail/chatter/web/form_renderer";

patch(FormRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.sqxPrefs = proxy(sqxChatterPrefs);
        this.sqxCollapsedRecords = proxy(sqxCollapsedRecords);
    },

    /** Whether the sheet and the chatter are laid out side by side. */
    sqxUseColumns() {
        const size = this.uiService.size;
        if (
            this.env.inDialog ||
            this.sqxPrefs.hiddenModels.includes(this.props.record.resModel)
        ) {
            return size >= SIZES.XXL;
        }
        if (this.sqxPrefs.position === "side") {
            return size >= SIZES.LG;
        }
        if (this.sqxPrefs.position === "bottom") {
            return false;
        }
        return size >= SIZES.XXL;
    },

    mailLayout(hasAttachmentContainer) {
        const layout = super.mailLayout(...arguments);
        if (layout === "NONE") {
            return layout;
        }
        if (this.sqxPrefs.hiddenModels.includes(this.props.record.resModel)) {
            return "NONE";
        }
        if (["SIDE_CHATTER", "COMBO"].includes(layout) && this.sqxPrefs.position === "bottom") {
            // The attachment preview needs the columns layout, left to wide screens.
            return "BOTTOM_CHATTER";
        }
        if (
            layout === "BOTTOM_CHATTER" &&
            this.sqxPrefs.position === "side" &&
            this.uiService.size >= SIZES.LG
        ) {
            return "SIDE_CHATTER";
        }
        return layout;
    },

    /** Inline style of the chatter container, for the width chosen by the user. */
    sqxChatterStyle(hasAttachmentContainer) {
        const aside = ["SIDE_CHATTER", "EXTERNAL_COMBO_XXL"].includes(
            this.mailLayout(hasAttachmentContainer)
        );
        if (!aside) {
            return "";
        }
        const { resModel, resId } = this.props.record;
        if (sqxIsCollapsed(this.sqxPrefs, this.sqxCollapsedRecords, resModel, resId)) {
            return "width: auto; flex-grow: 0;";
        }
        if (this.sqxPrefs.width) {
            return `width: ${this.sqxPrefs.width}px; flex-grow: 0;`;
        }
        return "";
    },
});
