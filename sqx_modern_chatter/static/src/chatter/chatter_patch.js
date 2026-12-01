import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { assignGetter } from "@mail/utils/common/misc";

import { onWillUnmount, proxy } from "@odoo/owl";

import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { localization } from "@web/core/l10n/localization";
import { download } from "@web/core/network/download";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { useLayoutEffect } from "@web/owl2/utils";

import { SqxChatterFilterBar, sqxActiveFilterCount } from "../components/filter_bar";
import {
    sqxChatterPrefs,
    sqxCollapsedRecords,
    sqxIsCollapsed,
    sqxSaveChatterPrefs,
    sqxSetCollapsed,
} from "../core/preferences";
import "../core/message_search_patch";

const MIN_WIDTH = 300;

// Loaded after the mail web patch of the chatter, which adds the search.
import "@mail/chatter/web/chatter_patch";

Object.assign(Chatter.components, { DropdownItem, SqxChatterFilterBar });

patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);
        Object.assign(this.state, { sqxFullscreen: false });
        this.sqxPrefs = proxy(sqxChatterPrefs);
        this.sqxCollapsedRecords = proxy(sqxCollapsedRecords);
        this.sqxPositions = [
            { id: "auto", label: _t("Automatic") },
            { id: "side", label: _t("On the side") },
            { id: "bottom", label: _t("Below the form") },
        ];
        onWillUnmount(() => this.sqxSetFullscreen(false));
        useLayoutEffect(
            (threadId) => {
                if (threadId) {
                    this.sqxMarkVisited(this.state.thread);
                }
            },
            () => [this.state.thread?.id]
        );
    },

    get subEnv() {
        const res = super.subEnv;
        // The props are read later than the sub env is built, as in mail.
        assignGetter(res.inChatter, {
            sqxHasActivities: () => this.webChatterProps.has_activities,
        });
        return res;
    },

    get sqxIsSearchOpen() {
        return this.state.activePanel === this.CHATTER_PANEL.SEARCH;
    },

    /** Number of filters in use, the search term included, shown on the search button. */
    get sqxActiveFilterCount() {
        return (
            sqxActiveFilterCount(this.messageSearch.sqxFilters) +
            (this.messageSearch.searchTerm ? 1 : 0)
        );
    },

    get sqxCollapsed() {
        const thread = this.state.thread;
        return sqxIsCollapsed(this.sqxPrefs, this.sqxCollapsedRecords, thread?.model, thread?.id);
    },

    /** Collapsing per record needs a saved record. */
    get sqxCanCollapse() {
        return !this.sqxPrefs.collapsePerRecord || Boolean(this.state.thread?.id);
    },

    /**
     * Resets the search and every filter, and closes the search bar. Mail
     * leaves the search alone when its panel is closed: the tabs of the
     * message types, always shown, keep a search running then.
     */
    closeSearch() {
        this.messageSearch.reset();
        return super.closeSearch(...arguments);
    },

    /** Closing the search bar keeps the tab of the message type, as it is still shown. */
    onClickSearch() {
        if (!this.sqxIsSearchOpen) {
            return super.onClickSearch(...arguments);
        }
        const { type } = this.messageSearch.sqxFilters;
        this.state.activePanel = this.CHATTER_PANEL.NONE;
        this.messageSearch.searchTerm = "";
        this.messageSearch.sqxFilters = type && type !== "all" ? { type } : {};
    },

    /**
     * @param {Object} filters
     * @param {Object} [options]
     * @param {boolean} [options.clearSearch] also clears the search term
     */
    sqxApplyFilters(filters, { clearSearch = false } = {}) {
        if (clearSearch) {
            this.messageSearch.searchTerm = "";
        }
        this.messageSearch.sqxFilters = filters;
    },

    /** @param {string} searchTerm */
    sqxSearch(searchTerm) {
        this.messageSearch.searchTerm = searchTerm || "";
    },

    async sqxMarkVisited(thread) {
        try {
            const visit = await rpc(
                "/sqx_modern_chatter/thread/visit",
                { thread_model: thread.model, thread_id: thread.id },
                { silent: true }
            );
            thread.sqxLastSeenMessageId = visit.last_message_id;
            this.sqxCollapsedRecords[`${thread.model},${thread.id}`] = visit.collapsed;
        } catch {
            // Only the "new" markers depend on it.
            thread.sqxLastSeenMessageId = 0;
        }
    },

    get sqxThreadOrder() {
        return this.sqxPrefs.oldestFirst ? "asc" : "desc";
    },

    sqxSetPosition(position) {
        sqxSaveChatterPrefs({ position, collapsed: false });
    },

    async sqxToggleHideLogs() {
        await sqxSaveChatterPrefs({ hideLogs: !this.sqxPrefs.hideLogs });
        await this.state.thread?.sqxReloadMessages();
    },

    sqxToggleThreads() {
        sqxSaveChatterPrefs({ threaded: !this.sqxPrefs.threaded });
    },

    sqxToggleOrder() {
        sqxSaveChatterPrefs({ oldestFirst: !this.sqxPrefs.oldestFirst });
    },

    sqxCollapse() {
        this.sqxSetFullscreen(false);
        sqxSetCollapsed(this.state.thread.model, this.state.thread.id, true);
    },

    sqxExpand() {
        sqxSetCollapsed(this.state.thread.model, this.state.thread.id, false);
    },

    sqxToggleCollapsePerRecord() {
        sqxSaveChatterPrefs({ collapsePerRecord: !this.sqxPrefs.collapsePerRecord, collapsed: false });
    },

    /** Hides the form so that the chatter takes the whole view. */
    sqxSetFullscreen(fullscreen) {
        this.state.sqxFullscreen = fullscreen;
        const form = this.rootRef()?.closest(".o_form_renderer");
        form?.classList.toggle("o-sqx-chatterFullscreen", fullscreen);
    },

    sqxToggleFullscreen() {
        this.sqxSetFullscreen(!this.state.sqxFullscreen);
    },

    sqxResetWidth() {
        sqxSaveChatterPrefs({ width: 0 });
    },

    /** @param {PointerEvent} ev */
    sqxStartResize(ev) {
        const container = this.rootRef()?.closest(".o-mail-Form-chatter");
        if (!container) {
            return;
        }
        ev.preventDefault();
        const isRtl = localization.direction === "rtl";
        const startX = ev.clientX;
        const startWidth = container.getBoundingClientRect().width;
        const maxWidth = Math.max(MIN_WIDTH, window.innerWidth - 400);
        let width = startWidth;
        const onMove = (moveEv) => {
            const delta = isRtl ? moveEv.clientX - startX : startX - moveEv.clientX;
            width = Math.min(Math.max(startWidth + delta, MIN_WIDTH), maxWidth);
            container.style.width = `${width}px`;
            container.style.flexGrow = "0";
        };
        const onUp = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            document.body.classList.remove("o-sqx-chatterResizing");
            if (width !== startWidth) {
                sqxSaveChatterPrefs({ width: Math.round(width) });
            }
        };
        document.body.classList.add("o-sqx-chatterResizing");
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
    },

    /** The chatter as CSV, with the filters and the search term on screen. */
    sqxExport() {
        const thread = this.state.thread;
        const filters = { ...this.messageSearch.sqxFilters };
        if (this.sqxPrefs.hideLogs && !filters.type) {
            filters.exclude_logs = true;
        }
        return download({
            url: "/sqx_modern_chatter/thread/export",
            data: {
                thread_model: thread.model,
                thread_id: thread.id,
                filters: JSON.stringify(filters),
                search_term: this.messageSearch.searchTerm || "",
            },
        });
    },

    sqxDownloadAll() {
        const name = (this.state.thread.displayName || "attachments").replace(/[\\/:*?"<>|]+/g, "_");
        return download({
            data: {
                file_ids: this.attachments.map((attachment) => attachment.id),
                zip_name: `${name}.zip`,
            },
            url: "/mail/attachment/zip",
        });
    },
});
