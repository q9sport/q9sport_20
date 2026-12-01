import { MessageSearchState } from "@mail/core/common/message_search_hook";

import { patch } from "@web/core/utils/patch";

import { sqxHasActiveFilters } from "../components/filter_bar";

const NO_FILTERS = Object.freeze({});

/**
 * The filters of the chatter ride on the search of Odoo: they make it active
 * on their own, run it again when they change, and go to the server with the
 * term, which the chatter of a record searches its own way, see
 * _sqx_full_text_domain.
 */
patch(MessageSearchState.prototype, {
    get sqxFilters() {
        return this._sqxFilters ?? NO_FILTERS;
    },

    set sqxFilters(filters) {
        // A search that found nothing may find something with other filters.
        this.lastEmptyTerm = undefined;
        this._sqxFilters = filters;
    },

    get sqxIsChatter() {
        return Boolean(this.thread?.sqxIsChatter);
    },

    get isActive() {
        return super.isActive || (this.sqxIsChatter && sqxHasActiveFilters(this.sqxFilters));
    },

    get deps() {
        return [...super.deps, this.sqxFilters];
    },

    /** @param {string} term */
    async fetchMessages(term) {
        if (!this.sqxIsChatter) {
            return super.fetchMessages(...arguments);
        }
        const before = this.loadMoreBeforeMessageId;
        this.loadMoreBeforeMessageId = undefined;
        const currentSearchId = ++this.searchId;
        const { count, messages } = await this.store.fetchStoreData(
            this.thread.getFetchRoute(),
            {
                ...this.thread.getFetchParams(),
                fetch_params: {
                    // Sent as typed: the server compares it with the text of
                    // the messages, not with their HTML.
                    search_term: term || undefined,
                    before: before ?? false,
                    sqx_filters: this.sqxFilters,
                },
            },
            { requestData: true }
        );
        if (currentSearchId !== this.searchId) {
            return; // Search was cleared or superseded during request.
        }
        this.searched = true;
        this.count = count;
        this.hasMore = messages.length === this.store.FETCH_LIMIT;
        if (before !== undefined) {
            this.messages.push(...messages);
        } else {
            this.messages = messages;
            if (messages.length === 0) {
                return false;
            }
        }
    },

    reset() {
        super.reset(...arguments);
        this._sqxFilters = NO_FILTERS;
    },
});
