/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { SaverScreen } from "@point_of_sale/app/screens/saver_screen/saver_screen";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";

patch(SaverScreen.prototype, {
    setup() {
        super.setup();
        this.pos = usePos();
    },
    /**
     * Returns the URL for the screensaver image if configured.
     * Uses /web/image/ endpoint which handles auth via session.
     */
    get screensaverImageUrl() {
        const config = this.pos && this.pos.config;
        if (!config) {
            return false;
        }
        // Stored flag only: the binary is not sent with the POS data.
        // write_date busts the browser cache after the image is replaced.
        if (config.has_screensaver_image) {
            const unique = encodeURIComponent(config.write_date || "");
            return `/web/image/pos.config/${config.id}/screensaver_image?unique=${unique}`;
        }
        return false;
    },
});
