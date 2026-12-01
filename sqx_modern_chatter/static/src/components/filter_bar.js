import { Component, proxy, signal, t, useProps } from "@odoo/owl";

import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { serializeDateTime } from "@web/core/l10n/dates";
import { rpc } from "@web/core/network/rpc";
import { useDebounced } from "@web/core/utils/timing";
import { useLayoutEffect } from "@web/owl2/utils";

const { DateTime } = luxon;

// Delay before the search runs, while the user types.
const SEARCH_DELAY = 350;

const FILTER_KEYS = [
    "type",
    "author_ids",
    "date_from",
    "date_to",
    "mentions_me",
    "starred",
    "pinned",
    "attachments",
    "new_after_id",
    "tracked_field_ids",
];

/**
 * Number of filters in use: a list of authors or of fields counts as one.
 *
 * @param {Object} filters
 */
export function sqxActiveFilterCount(filters) {
    return FILTER_KEYS.filter((key) => {
        const value = filters?.[key];
        if (key === "type") {
            return Boolean(value) && value !== "all";
        }
        return Array.isArray(value) ? value.length > 0 : Boolean(value);
    }).length;
}

/** @param {Object} filters */
export function sqxHasActiveFilters(filters) {
    return sqxActiveFilterCount(filters) > 0;
}

/**
 * Search and filters of the chatter: they run on the server, so they cover the
 * whole history and not only what is loaded. The tabs of the message types are
 * always shown, the search and the other filters once the bar is expanded.
 */
export class SqxChatterFilterBar extends Component {
    static template = "sqx_modern_chatter.ChatterFilterBar";
    static components = { Dropdown, DropdownItem };
    props = useProps({
        thread: t.object(),
        filters: t.object(),
        searchTerm: t.string().optional(),
        expanded: t.boolean(),
        onApply: t.function(),
        onSearch: t.function(),
        onClose: t.function(),
    });

    searchRef = signal.ref();

    setup() {
        this.state = proxy({
            data: null,
            datePreset: this.props.filters.sqxDatePreset || "any",
            customFrom: this.props.filters.sqxCustomFrom || "",
            customTo: this.props.filters.sqxCustomTo || "",
            searchTerm: this.props.searchTerm || "",
        });
        this.debouncedSearch = useDebounced(() => this.search(), SEARCH_DELAY);
        this.types = [
            { id: "all", label: _t("All") },
            { id: "message", label: _t("Messages") },
            { id: "note", label: _t("Notes") },
            { id: "log", label: _t("Logs") },
        ];
        this.datePresets = [
            { id: "any", label: _t("Any time") },
            { id: "today", label: _t("Today") },
            { id: "yesterday", label: _t("Yesterday") },
            { id: "7days", label: _t("Last 7 days") },
            { id: "30days", label: _t("Last 30 days") },
            { id: "custom", label: _t("Custom range") },
        ];
        useLayoutEffect(
            (expanded) => {
                if (expanded) {
                    // Counters are loaded on demand, and again at each opening.
                    this.loadData();
                    this.searchRef()?.focus();
                }
            },
            () => [this.props.expanded]
        );
        useLayoutEffect(
            (searchTerm) => {
                // The term is cleared by the chatter, for instance to post a message.
                if (!searchTerm && this.state.searchTerm) {
                    this.debouncedSearch.cancel();
                    this.state.searchTerm = "";
                }
            },
            () => [this.props.searchTerm]
        );
    }

    search() {
        this.debouncedSearch.cancel();
        if (this.state.searchTerm.trim() !== (this.props.searchTerm || "").trim()) {
            this.props.onSearch(this.state.searchTerm.trim());
        }
    }

    /** @param {InputEvent} ev */
    onSearchInput(ev) {
        this.state.searchTerm = ev.target.value;
        this.debouncedSearch();
    }

    /**
     * @param {"customFrom"|"customTo"} key
     * @param {InputEvent} ev
     */
    onDateInput(key, ev) {
        this.state[key] = ev.target.value;
    }

    /** @param {KeyboardEvent} ev */
    onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            this.search();
        } else if (ev.key === "Escape") {
            ev.stopPropagation();
            this.props.onClose();
        }
    }

    clearSearch() {
        this.state.searchTerm = "";
        this.search();
        this.searchRef()?.focus();
    }

    async loadData() {
        try {
            this.state.data = await rpc(
                "/sqx_modern_chatter/thread/filter_data",
                { thread_model: this.props.thread.model, thread_id: this.props.thread.id },
                { silent: true }
            );
        } catch {
            // The filters still work without the counters.
            this.state.data = null;
        }
    }

    get filters() {
        return this.props.filters;
    }

    get isActive() {
        return sqxHasActiveFilters(this.filters);
    }

    get currentType() {
        return this.filters.type || "all";
    }

    get authorLabel() {
        const selected = this.filters.author_ids || [];
        if (!selected.length) {
            return _t("Author");
        }
        if (selected.length === 1) {
            const author = this.state.data?.authors.find(({ id }) => id === selected[0]);
            return author ? author.name : _t("1 author");
        }
        return _t("%(count)s authors", { count: selected.length });
    }

    get trackedFieldLabel() {
        const selected = this.filters.tracked_field_ids || [];
        if (!selected.length) {
            return _t("Changes");
        }
        if (selected.length === 1) {
            const field = this.state.data?.tracked_fields.find(({ id }) => id === selected[0]);
            return field ? field.name : _t("1 field");
        }
        return _t("%(count)s fields", { count: selected.length });
    }

    isTrackedFieldSelected(fieldId) {
        return (this.filters.tracked_field_ids || []).includes(fieldId);
    }

    toggleTrackedField(fieldId) {
        const selected = new Set(this.filters.tracked_field_ids || []);
        if (selected.has(fieldId)) {
            selected.delete(fieldId);
        } else {
            selected.add(fieldId);
        }
        this.apply({ tracked_field_ids: [...selected] });
    }

    get dateLabel() {
        const preset = this.datePresets.find(({ id }) => id === this.state.datePreset);
        return this.state.datePreset === "any" ? _t("Date") : preset.label;
    }

    get hasLastVisit() {
        return Boolean(this.props.thread.sqxLastSeenMessageId);
    }

    apply(changes) {
        this.props.onApply({ ...this.filters, ...changes });
    }

    setType(type) {
        this.apply({ type });
    }

    isAuthorSelected(authorId) {
        return (this.filters.author_ids || []).includes(authorId);
    }

    toggleAuthor(authorId) {
        const selected = new Set(this.filters.author_ids || []);
        if (selected.has(authorId)) {
            selected.delete(authorId);
        } else {
            selected.add(authorId);
        }
        this.apply({ author_ids: [...selected] });
    }

    setDatePreset(preset) {
        this.state.datePreset = preset;
        if (preset === "custom") {
            this.applyCustomRange();
            return;
        }
        const now = DateTime.local();
        const from = {
            any: null,
            today: now.startOf("day"),
            yesterday: now.minus({ days: 1 }).startOf("day"),
            "7days": now.minus({ days: 6 }).startOf("day"),
            "30days": now.minus({ days: 29 }).startOf("day"),
        }[preset];
        const to = preset === "yesterday" ? now.minus({ days: 1 }).endOf("day") : null;
        this.apply({
            date_from: from ? serializeDateTime(from) : false,
            date_to: to ? serializeDateTime(to) : false,
            sqxDatePreset: preset,
        });
    }

    applyCustomRange() {
        const from = DateTime.fromISO(this.state.customFrom);
        const to = DateTime.fromISO(this.state.customTo);
        this.apply({
            date_from: from.isValid ? serializeDateTime(from.startOf("day")) : false,
            date_to: to.isValid ? serializeDateTime(to.endOf("day")) : false,
            sqxDatePreset: "custom",
            sqxCustomFrom: this.state.customFrom,
            sqxCustomTo: this.state.customTo,
        });
    }

    toggle(key) {
        this.apply({ [key]: !this.filters[key] });
    }

    toggleNew() {
        this.apply({
            new_after_id: this.filters.new_after_id ? false : this.props.thread.sqxLastSeenMessageId,
        });
    }

    get hasSomethingToReset() {
        return this.isActive || Boolean(this.props.searchTerm);
    }

    reset() {
        this.state.datePreset = "any";
        this.state.customFrom = "";
        this.state.customTo = "";
        this.debouncedSearch.cancel();
        this.state.searchTerm = "";
        this.props.onApply({}, { clearSearch: true });
    }
}
