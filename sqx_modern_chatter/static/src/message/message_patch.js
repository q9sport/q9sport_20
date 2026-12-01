import { Message } from "@mail/core/common/message";

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(Message.prototype, {
    /** Arrived on the record since the previous visit of the user. */
    get sqxIsNew() {
        const thread = this.props.thread;
        return Boolean(
            this.env.inChatter &&
                !this.env.messageCard &&
                thread?.sqxLastSeenMessageId &&
                this.message.persistent &&
                this.message.id > thread.sqxLastSeenMessageId &&
                !this.message.isSelfAuthored
        );
    },

    get sqxThreadInfo() {
        const thread = this.props.thread;
        if (!this.env.inChatter || this.env.messageCard || !thread?.sqxIsThreaded) {
            return null;
        }
        const { rootOf, replies } = thread.sqxThreads;
        const root = rootOf.get(this.message.id);
        if (!root) {
            return null;
        }
        return { root, replies: replies.get(this.message.id) || [] };
    },

    get sqxReplyCount() {
        return this.sqxThreadInfo?.replies.length || 0;
    },

    get sqxRepliesLabel() {
        return this.sqxReplyCount === 1
            ? _t("1 reply")
            : _t("%(count)s replies", { count: this.sqxReplyCount });
    },

    get sqxRepliesToggleTitle() {
        return this.message.sqxRepliesCollapsed ? _t("Show the replies") : _t("Hide the replies");
    },

    sqxToggleReplies() {
        this.message.sqxRepliesCollapsed = !this.message.sqxRepliesCollapsed;
    },

    get attClass() {
        const info = this.sqxThreadInfo;
        const isReply = Boolean(info && info.root !== this.message);
        return {
            ...super.attClass,
            "o-sqx-Message-reply": isReply,
            // The quote of the parent is useless right below the parent itself.
            "o-sqx-Message-directReply":
                isReply && this.message.sqx_reply_to_id?.eq(info.root),
        };
    },

    get sqxIsPinned() {
        return Boolean(this.env.inChatter && this.message.pinned_at && this.message.sqxIsChatterMessage);
    },
});
