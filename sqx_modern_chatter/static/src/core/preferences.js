import { proxy } from "@odoo/owl";

import { rpc } from "@web/core/network/rpc";
import { session } from "@web/session";

const initial = session.sqx_modern_chatter || {};

/** Chatter preferences of the current user, shared by every form. */
export const sqxChatterPrefs = proxy({
    position: initial.position || "auto",
    width: initial.width || 0,
    collapsed: Boolean(initial.collapsed),
    collapsePerRecord: Boolean(initial.collapse_per_record),
    hideLogs: Boolean(initial.hide_logs),
    oldestFirst: Boolean(initial.oldest_first),
    threaded: initial.threaded !== false,
    hiddenModels: initial.hidden_models || [],
});

const SERVER_KEYS = {
    position: "sqx_chatter_position",
    width: "sqx_chatter_width",
    collapsed: "sqx_chatter_collapsed",
    collapsePerRecord: "sqx_chatter_collapse_per_record",
    hideLogs: "sqx_chatter_hide_logs",
    oldestFirst: "sqx_chatter_oldest_first",
    threaded: "sqx_chatter_flat",
};

/** @param {Object} values subset of the preferences, applied at once and saved */
export async function sqxSaveChatterPrefs(values) {
    Object.assign(sqxChatterPrefs, values);
    const serverValues = {};
    for (const [key, value] of Object.entries(values)) {
        if (key === "threaded") {
            // Stored the other way round, so that threads are on by default.
            serverValues[SERVER_KEYS[key]] = !value;
        } else if (SERVER_KEYS[key]) {
            serverValues[SERVER_KEYS[key]] = value;
        }
    }
    await rpc("/sqx_modern_chatter/preferences", { values: serverValues }, { silent: true });
}

/** Records whose chatter is collapsed, as "model,id", when collapsed per record. */
export const sqxCollapsedRecords = proxy({});

/**
 * Pass the objects returned by useState, so that the component is rendered
 * again when the chatter is collapsed or expanded.
 *
 * @param {Object} prefs sqxChatterPrefs
 * @param {Object} collapsedRecords sqxCollapsedRecords
 * @param {string} model
 * @param {number|false} id
 */
export function sqxIsCollapsed(prefs, collapsedRecords, model, id) {
    if (!prefs.collapsePerRecord) {
        return prefs.collapsed;
    }
    return Boolean(id && collapsedRecords[`${model},${id}`]);
}

/**
 * @param {string} model
 * @param {number|false} id
 * @param {boolean} collapsed
 */
export async function sqxSetCollapsed(model, id, collapsed) {
    if (!sqxChatterPrefs.collapsePerRecord) {
        await sqxSaveChatterPrefs({ collapsed });
        return;
    }
    if (!id) {
        return;
    }
    sqxCollapsedRecords[`${model},${id}`] = collapsed;
    await rpc(
        "/sqx_modern_chatter/thread/collapse",
        { thread_model: model, thread_id: id, collapsed },
        { silent: true }
    );
}
