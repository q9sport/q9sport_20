import { Thread } from "@mail/core/common/thread";

import { proxy } from "@odoo/owl";

import { patch } from "@web/core/utils/patch";

import { sqxChatterPrefs } from "../core/preferences";

patch(Thread.prototype, {
    setup() {
        super.setup(...arguments);
        this.sqxPrefs = proxy(sqxChatterPrefs);
    },

    get sqxThreaded() {
        return Boolean(this.env.inChatter && this.sqxPrefs.threaded && this.props.thread.sqxIsChatter);
    },

    /** Each message followed by its replies, oldest reply first. */
    get orderedMessages() {
        const messages = super.orderedMessages;
        if (!this.sqxThreaded) {
            return messages;
        }
        const { rootOf, replies } = this.props.thread.sqxThreads;
        const ordered = [];
        for (const message of messages) {
            if (rootOf.get(message.id) && rootOf.get(message.id) !== message) {
                continue;
            }
            ordered.push(message);
            if (!message.sqxRepliesCollapsed) {
                ordered.push(...(replies.get(message.id) || []));
            }
        }
        return ordered;
    },

    /** @param {import("models").Message} message */
    sqxIsReply(message) {
        if (!this.sqxThreaded) {
            return false;
        }
        const root = this.props.thread.sqxThreads.rootOf.get(message.id);
        return Boolean(root && root !== message);
    },
});
