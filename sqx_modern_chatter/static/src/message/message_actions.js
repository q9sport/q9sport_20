import { messageActionsRegistry, registerMessageAction } from "@mail/core/common/message_actions";

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

import { SqxRemindDialog } from "../components/remind_dialog";

// Logs of the chatter: nobody answers a field change.
const LOG_MESSAGE_TYPES = ["notification", "tracking"];

function canActOnChatterMessage({ message, owner, thread }) {
    return Boolean(
        owner.env.inChatter &&
            !owner.env.messageCard &&
            message.sqxIsChatterMessage &&
            thread?.canPostMessage
    );
}

function canScheduleOnChatterMessage(params) {
    return canActOnChatterMessage(params) && params.owner.env.inChatter.sqxHasActivities;
}

function canReplyInThread(params) {
    return canActOnChatterMessage(params) && !LOG_MESSAGE_TYPES.includes(params.message.message_type);
}

registerMessageAction("sqx-remind", {
    condition: canScheduleOnChatterMessage,
    icon: "alarm_add",
    name: _t("Remind me"),
    onSelected: ({ message, store }) =>
        store.env.services.dialog.add(SqxRemindDialog, { message }),
    sequence: 66,
});

registerMessageAction("sqx-activity", {
    condition: canScheduleOnChatterMessage,
    icon: "calendar_add_on",
    name: _t("Create an activity"),
    onSelected: ({ message, store, thread }) =>
        store.env.services.action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Schedule Activity"),
                res_model: "mail.activity.schedule",
                views: [[false, "form"]],
                target: "new",
                context: {
                    active_model: thread.model,
                    active_ids: [thread.id],
                    active_id: thread.id,
                    default_note: message.body,
                },
            },
            { onClose: () => thread.fetchThreadData(["activities"]) }
        ),
    sequence: 67,
});

/**
 * One Reply in the chatter: the one of mail, which mentions the author of a
 * note, also answers the message itself, so that the answer shows below it.
 */
patch(messageActionsRegistry.get("reply-to"), {
    condition(params) {
        return super.condition(params) || canReplyInThread(params);
    },

    onSelected(params) {
        if (!canReplyInThread(params)) {
            return super.onSelected(params);
        }
        const { message, owner, thread } = params;
        const composer = thread.composer;
        const wasReplying = message.eq(composer.replyToMessage);
        super.onSelected(params);
        if (wasReplying) {
            // Mail cancels the reply on a second click.
            composer.replyToMessage = undefined;
            return;
        }
        composer.replyToMessage = message;
        if (!message.isNote) {
            // An email is answered by email, a note by a note.
            owner.env.inChatter.toggleComposer("message", { force: true });
        }
    },
});
