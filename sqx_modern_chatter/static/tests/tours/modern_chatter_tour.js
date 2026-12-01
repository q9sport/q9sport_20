import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("sqx_modern_chatter_tour", {
    steps: () => [
        {
            content: "Open the pinned messages of Odoo",
            trigger: ".o-mail-Chatter-topbar button[title='Pinned Messages']",
            run: "click",
        },
        {
            content: "The pinned message is listed",
            trigger: ".o-mail-pinnedMessages .o-mail-Message:contains(Customer message body)",
        },
        {
            content: "The tabs of the message types are always shown",
            trigger: ".o-sqx-ChatterFilterBar .o-sqx-ChatterFilterBar-type[name=note]",
        },
        {
            content: "Open the search and the filters",
            trigger: ".o-mail-Chatter-topbar button[title='Search Messages']",
            run: "click",
        },
        {
            content: "Search while typing, words in any order",
            trigger: ".o-sqx-ChatterFilterBar-search input",
            run: "edit body internal",
        },
        {
            content: "The note is found without pressing Enter",
            trigger: ".o-mail-SearchMessageResult .o-mail-Message:contains(Internal note body)",
        },
        {
            content: "The search is counted on the search button",
            trigger: ".o-mail-Chatter-topbar .o-sqx-Chatter-filterCount:contains(1)",
        },
        {
            content: "Search a quote, as typed",
            trigger: ".o-sqx-ChatterFilterBar-search input",
            run: "edit don't forget",
        },
        {
            content: "The term is sent as typed, not as HTML",
            trigger: ".o-mail-SearchMessageResult .o-mail-Message:contains(site visit)",
        },
        {
            content: "Clear the search",
            trigger: ".o-sqx-ChatterFilterBar-searchClear",
            run: "click",
        },
        {
            content: "Counters are loaded",
            trigger: ".o-sqx-ChatterFilterBar-type[name=note] .o-sqx-ChatterFilterBar-count:contains(1)",
        },
        {
            content: "Show internal notes only",
            trigger: ".o-sqx-ChatterFilterBar-type[name=note]",
            run: "click",
        },
        {
            content: "The note is found",
            trigger: ".o-mail-SearchMessageResult .o-mail-Message:contains(Internal note body)",
        },
        {
            content: "Close the search bar",
            trigger: ".o-mail-Chatter-topbar button[title='Search Messages']",
            run: "click",
        },
        {
            content: "The tab stays selected, the notes stay filtered",
            trigger: ".o-sqx-ChatterFilterBar-type[name=note].btn-primary",
        },
        {
            content: "The customer message is still filtered out",
            trigger: ".o-mail-SearchMessageResult:not(:has(.o-mail-Message:contains(Customer message body)))",
        },
        {
            content: "Open the search bar again",
            trigger: ".o-mail-Chatter-topbar button[title='Search Messages']",
            run: "click",
        },
        {
            content: "The customer message is filtered out",
            trigger: ".o-mail-SearchMessageResult:not(:has(.o-mail-Message:contains(Customer message body)))",
        },
        {
            content: "Clear the filters",
            trigger: ".o-sqx-ChatterFilterBar-reset",
            run: "click",
        },
        {
            content: "The full thread is back",
            trigger: ".o-mail-Thread .o-mail-Message:contains(Customer message body)",
        },
        {
            content: "Open the pinned messages again",
            trigger: ".o-mail-Chatter-topbar button[title='Pinned Messages']",
            run: "click",
        },
        {
            content: "Unpin from the pinned messages",
            trigger: ".o-mail-pinnedMessages button[title=Unpin]",
            run: "click",
        },
        {
            content: "The message left the pinned messages",
            trigger: ".o-mail-pinnedMessages:not(:has(.o-mail-Message:contains(Customer message body)))",
        },
        {
            content: "Close the pinned messages",
            trigger: ".o-mail-Chatter-topbar button[title='Pinned Messages']",
            run: "click",
        },
        {
            content: "The reply sits right below the message it answers",
            trigger: ".o-mail-Thread .o-sqx-Message-reply:contains(Answer to the customer message)",
        },
        {
            content: "Collapse the thread",
            trigger: ".o-mail-Thread .o-mail-Message:contains(Customer message body) .o-sqx-Message-repliesToggle:contains(1 reply)",
            run: "click",
        },
        {
            content: "The reply is hidden",
            trigger: ".o-mail-Thread:not(:has(.o-mail-Message:contains(Answer to the customer message)))",
        },
        {
            content: "Expand the thread again",
            trigger: ".o-mail-Thread .o-sqx-Message-repliesToggle",
            run: "click",
        },
        {
            content: "The reply is back",
            trigger: ".o-mail-Thread .o-sqx-Message-reply:contains(Answer to the customer message)",
        },
        {
            content: "The creation log is shown",
            trigger: ".o-mail-Thread .o-mail-Message:contains(Contact created)",
        },
        {
            content: "Open the chatter options",
            trigger: ".o-sqx-Chatter-options",
            run: "click",
        },
        {
            content: "Hide the system logs",
            trigger: ".o-sqx-ChatterOptions-menu [name=hide_logs]",
            run: "click",
        },
        {
            content: "The log is gone, the messages stay",
            trigger: ".o-mail-Thread:not(:has(.o-mail-Message:contains(Contact created))) .o-mail-Message:contains(Customer message body)",
        },
        {
            content: "Collapse the chatter from its top bar",
            trigger: ".o-mail-Chatter-topbar .o-sqx-Chatter-collapse",
            run: "click",
        },
        {
            content: "Only the button to show it is left",
            trigger: ".o-sqx-Chatter-expand",
            run: "click",
        },
        {
            content: "The chatter is back",
            trigger: ".o-mail-Chatter-topbar .o-sqx-Chatter-options",
        },
    ],
});
