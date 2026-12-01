import { SIZES } from "@web/core/ui/ui_utils";
import { patch } from "@web/core/utils/patch";
import { setAttributes } from "@web/core/utils/xml";
import { FormCompiler } from "@web/views/form/form_compiler";

// Loaded after the mail patch that moves the chatter next to the sheet.
import "@mail/chatter/web/form_compiler";

patch(FormCompiler.prototype, {
    compile(node, params) {
        const res = super.compile(node, params);
        // The form decides alone to use columns, on XXL screens: the chatter
        // position of the user is taken into account instead.
        const form = res.matches?.(".o_form_renderer") ? res : res.querySelector(".o_form_renderer");
        const formClass = form?.getAttribute("t-attf-class");
        const nativeCondition = `__comp__.uiService.size < ${SIZES.XXL}`;
        if (formClass?.includes(nativeCondition)) {
            form.setAttribute(
                "t-attf-class",
                formClass.replace(nativeCondition, "!__comp__.sqxUseColumns()")
            );
        }
        const container = res.querySelector(".o-mail-Form-chatter:not(.o-isInFormSheetBg)");
        if (container) {
            const hasPreview = Boolean(res.querySelector(".o_attachment_preview"));
            setAttributes(container, {
                "t-att-style": `__comp__.sqxChatterStyle(${hasPreview})`,
            });
        }
        return res;
    },
});
