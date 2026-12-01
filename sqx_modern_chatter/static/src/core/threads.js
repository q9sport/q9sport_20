/**
 * Groups the replies of a chatter under the message they answer.
 *
 * A reply to a reply joins the same thread: threads have one level, like
 * in Slack, so that deep conversations stay readable in a narrow chatter.
 */

/**
 * The message a reply answers, as chosen with the Reply action. parent_id is
 * not used: Odoo sets it on every chatter message.
 *
 * @param {import("models").Message} message
 */
export function sqxParentOf(message) {
    return message.sqx_reply_to_id;
}

/**
 * @param {import("models").Message[]} messages
 * @returns {{ rootOf: Map<number, import("models").Message>, replies: Map<number, import("models").Message[]> }}
 */
export function sqxGroupReplies(messages) {
    const byId = new Map(messages.map((message) => [message.id, message]));
    const rootOf = new Map();
    const replies = new Map();
    for (const message of messages) {
        let root = message;
        const seen = new Set([message.id]);
        let parent = sqxParentOf(root);
        while (parent && byId.has(parent.id) && !seen.has(parent.id)) {
            root = byId.get(parent.id);
            seen.add(root.id);
            parent = sqxParentOf(root);
        }
        rootOf.set(message.id, root);
        if (root !== message) {
            if (!replies.has(root.id)) {
                replies.set(root.id, []);
            }
            replies.get(root.id).push(message);
        }
    }
    for (const list of replies.values()) {
        list.sort((a, b) => a.id - b.id);
    }
    return { rootOf, replies };
}
