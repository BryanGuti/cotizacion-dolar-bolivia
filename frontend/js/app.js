
/* =========================================================
   1. APPLICATION STATE
   ========================================================= */

const state = {
    data: null,
    currentData: null,
    operation: "buy",
    display: "money",
    isLoading: false
};

let chartRequestId = 0;
let availableQuoteDates = new Set();
let mobileCalendarMonth = null;


/* =========================================================
   2. DOM ELEMENTS
   ========================================================= */

const elements = {
    officialRate: document.getElementById("official-rate"),
    headerUpdatedAt: document.getElementById("header-updated-at"),
    headerUpdatedDate: document.querySelector(".header__updated-date"),
    headerUpdatedTime: document.querySelector(".header__updated-time"),
    quoteDate: document.getElementById("quote-date"),
    quoteDateStatus: document.getElementById("quote-date-status"),
    mobileCalendar: document.getElementById("mobile-date-picker"),
    mobileCalendarTrigger: document.getElementById("mobile-date-trigger"),
    mobileCalendarSelected: document.getElementById("mobile-date-selected"),
    mobileCalendarPanel: document.getElementById("mobile-date-panel"),
    mobileCalendarMonth: document.getElementById("mobile-date-month"),
    mobileCalendarDays: document.getElementById("mobile-date-days"),
    mobileCalendarPrevious: document.getElementById("mobile-date-previous"),
    mobileCalendarNext: document.getElementById("mobile-date-next"),

    entityList: document.getElementById("entity-list"),
    entityItems: document.getElementById("entity-list-items"),

    operationButtons: document.querySelectorAll(
        '[data-mode-toggle="operation"]'
    ),
    operationSwitch: document.querySelector(
        ".control-group--operation .segmented-control"
    ),

    displayButtons: document.querySelectorAll(
        '[data-mode-toggle="display"]'
    ),
    displayToggle: document.getElementById("entity-display-toggle"),

    calculatorOpen: document.getElementById("compare-open"),

    modal: document.getElementById("entity-modal"),
    modalClose: document.getElementById("modal-close"),
    modalCalculate: document.getElementById("modal-compare"),
    modalEntityStatus: document.getElementById("modal-entity-status"),

    calculatorModal: document.getElementById("compare-modal"),
    calculatorStatus: document.getElementById("compare-status"),
    calculatorResults: document.getElementById("comparison-results"),
    calculatorDetails: document.getElementById("comparison-details"),
    calculatorHeading: document.getElementById("calculation-heading"),
    calculatorAmount: document.getElementById("usd-amount"),
    calculatorEntityLabel: document.getElementById("calculator-entity-label"),
    calculatorPrimarySelect: document.getElementById("base-bank"),
    calculatorCompareSelect: document.getElementById("compare-bank"),
    calculatorCompareField: document.getElementById("calculator-compare-field"),
    calculatorModeButtons: document.querySelectorAll(
        "button[data-calculator-mode]"
    ),
    calculatorModeSwitch: document.querySelector(
        ".calculator__switch--primary"
    ),
    calculatorOperationButtons: document.querySelectorAll(
        "button[data-calculator-operation]"
    ),
    calculatorOperationSwitch: document.querySelector(
        ".calculator__switch--operation"
    ),

    officialOpen: document.getElementById("official-rate-open"),
    officialModal: document.getElementById("official-modal"),
    officialModalClose: document.getElementById("official-modal-close"),
    officialModalDate: document.getElementById("official-modal-date"),

    modalChartStatus: document.getElementById("modal-chart-status"),
    officialChartStatus: document.getElementById("official-chart-status"),

    ratesChart: document.getElementById("rates-chart"),
    moneyChart: document.getElementById("money-chart"),
    percentageChart: document.getElementById("percentage-chart"),

    officialRatesChart: document.getElementById("official-rates-chart"),
    officialMoneyChart: document.getElementById("official-money-chart"),
    officialPercentageChart: document.getElementById(
        "official-percentage-chart"
    ),
};


function createChartInstances() {
    return {
        rates: null,
        money: null,
        percentage: null,
    };
}


const chartState = {
    entity: {
        instances: createChartInstances(),
        data: [],
        period: "all",
        status: elements.modalChartStatus,
        periodButtons: [...document.querySelectorAll(
            "#entity-modal [data-period]"
        )],
        canvases: {
            rates: elements.ratesChart,
            money: elements.moneyChart,
            percentage: elements.percentageChart,
        },
    },

    official: {
        instances: createChartInstances(),
        data: [],
        period: "all",
        status: elements.officialChartStatus,
        periodButtons: [...document.querySelectorAll(
            "#official-modal [data-period]"
        )],
        canvases: {
            rates: elements.officialRatesChart,
            money: elements.officialMoneyChart,
            percentage: elements.officialPercentageChart,
        },
    },
};


/* =========================================================
   3. FORMATTERS
   ========================================================= */

const numberFormatter = new Intl.NumberFormat("es-BO", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
});

const groupDifferenceFormatter = new Intl.NumberFormat("es-BO", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 2
});


function formatRate(value) {
    return numberFormatter.format(value);
}


function formatGroupDifference(value) {
    const sign = value > 0 ? "+" : "";

    return `${sign}${groupDifferenceFormatter.format(
        Number(value.toFixed(2))
    )} Bs.`;
}


function formatDifference(value, type) {
    const sign = value > 0 ? "+" : "";

    if (type === "money") {
        return `${sign}${formatRate(value)} Bs.`;
    }

    return `${sign}${formatRate(value)} %`;
}


function dailyChangeTone(change, reverseDirection = false) {
    if (!change || change.money === 0) {
        return "neutral";
    }

    if (reverseDirection) {
        return change.money < 0 ? "up" : "down";
    }

    return change.money < 0 ? "down" : "up";
}


function describeDailyChange(change, display = "both") {
    if (!change) {
        return "No hay una cotización anterior disponible para comparar.";
    }

    if (change.money === 0) {
        return "La cotización no varió respecto a la cotización anterior.";
    }

    const direction = change.money < 0 ? "Bajó" : "Subió";
    const value = display === "money"
        ? `${formatRate(Math.abs(change.money))} bolivianos`
        : display === "percentage"
            ? `${formatRate(Math.abs(change.percentage))} por ciento`
            : `${formatRate(Math.abs(change.money))} bolivianos ` +
                `(${formatRate(Math.abs(change.percentage))} por ciento)`;

    return `${direction} ${value} respecto a la cotización anterior.`;
}


function formatDailyChange(change, display = "both") {
    if (!change) {
        return "Sin dato previo";
    }

    const arrow = change.money < 0 ? "↓" : change.money > 0 ? "↑" : "→";
    const moneySign = change.money > 0 ? "+" : change.money < 0 ? "−" : "";
    const percentageSign = change.percentage > 0
        ? "+"
        : change.percentage < 0
            ? "−"
            : "";

    const moneyValue = `${moneySign}${formatRate(Math.abs(change.money))} Bs.`;
    const percentageValue =
        `${percentageSign}${formatRate(Math.abs(change.percentage))}%`;

    if (display === "money") {
        return `${arrow} ${moneyValue}`;
    }

    if (display === "percentage") {
        return `${arrow} ${percentageValue}`;
    }

    return `${arrow} ${moneyValue} (${percentageValue})`;
}


function formatDate(value) {
    if (!value) {
        return "--";
    }

    const date = new Date(`${value}T12:00:00`);

    if (Number.isNaN(date.getTime())) {
        return value;
    }

    return new Intl.DateTimeFormat("es-BO", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        timeZone: "America/La_Paz"
    }).format(date);
}


function parseISODate(value) {
    const [year, month, day] = value.split("-").map(Number);
    return new Date(year, month - 1, day, 12);
}


function toISODate(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");

    return `${year}-${month}-${day}`;
}


function formatAccessibleDate(value) {
    return new Intl.DateTimeFormat("es-BO", {
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric",
        timeZone: "America/La_Paz",
    }).format(parseISODate(value));
}


function calendarMonthIndex(date) {
    return date.getFullYear() * 12 + date.getMonth();
}


function renderMobileCalendar() {
    if (!state.currentData || !mobileCalendarMonth) {
        return;
    }

    const availableDates = [...availableQuoteDates].sort();
    if (availableDates.length === 0) {
        return;
    }

    const firstAvailableDate = parseISODate(availableDates[0]);
    const lastAvailableDate = parseISODate(availableDates[availableDates.length - 1]);
    const year = mobileCalendarMonth.getFullYear();
    const month = mobileCalendarMonth.getMonth();
    const firstOfMonth = new Date(year, month, 1, 12);
    const daysInMonth = new Date(year, month + 1, 0, 12).getDate();
    const mondayFirstOffset = (firstOfMonth.getDay() + 6) % 7;
    const selectedDate = state.data.selectedDate;
    const monthLabel = new Intl.DateTimeFormat("es-BO", {
        month: "long",
        year: "numeric",
        timeZone: "America/La_Paz",
    }).format(firstOfMonth);

    elements.mobileCalendarMonth.textContent =
        monthLabel.charAt(0).toLocaleUpperCase("es-BO") + monthLabel.slice(1);
    elements.mobileCalendarPrevious.disabled =
        calendarMonthIndex(firstOfMonth) <= calendarMonthIndex(firstAvailableDate);
    elements.mobileCalendarNext.disabled =
        calendarMonthIndex(firstOfMonth) >= calendarMonthIndex(lastAvailableDate);
    elements.mobileCalendarDays.replaceChildren();

    for (let offset = 0; offset < mondayFirstOffset; offset += 1) {
        const emptyDay = document.createElement("li");
        emptyDay.setAttribute("aria-hidden", "true");
        elements.mobileCalendarDays.append(emptyDay);
    }

    const today = toISODate(new Date());
    for (let day = 1; day <= daysInMonth; day += 1) {
        const date = new Date(year, month, day, 12);
        const dateValue = toISODate(date);
        const isAvailable = availableQuoteDates.has(dateValue);
        const item = document.createElement("li");
        const dayButton = document.createElement("button");

        dayButton.type = "button";
        dayButton.className = "mobile-date-picker__day";
        dayButton.textContent = String(day);
        dayButton.disabled = !isAvailable;
        dayButton.dataset.date = dateValue;
        dayButton.setAttribute("aria-label", isAvailable
            ? formatAccessibleDate(dateValue)
            : `${formatAccessibleDate(dateValue)}, sin cotización disponible`);
        dayButton.setAttribute("aria-pressed", String(dateValue === selectedDate));

        if (dateValue === selectedDate) {
            dayButton.classList.add("is-selected");
        }
        if (dateValue === today) {
            dayButton.setAttribute("aria-current", "date");
        }

        dayButton.addEventListener("click", () => selectMobileCalendarDate(dateValue));
        item.append(dayButton);
        elements.mobileCalendarDays.append(item);
    }
}


function updateMobileCalendarSelection(date) {
    if (!date || !elements.mobileCalendarSelected) {
        return;
    }

    elements.mobileCalendarSelected.textContent = formatDate(date);
    elements.mobileCalendarTrigger.setAttribute(
        "aria-label",
        `Fecha seleccionada: ${formatAccessibleDate(date)}. Abrir calendario.`
    );
    if (elements.mobileCalendarPanel && !elements.mobileCalendarPanel.hidden) {
        mobileCalendarMonth = parseISODate(date);
        renderMobileCalendar();
    }
}


function openMobileCalendar() {
    if (!state.currentData) {
        return;
    }

    mobileCalendarMonth = parseISODate(state.data.selectedDate);
    renderMobileCalendar();
    elements.mobileCalendarPanel.hidden = false;
    elements.mobileCalendarTrigger.setAttribute("aria-expanded", "true");

    const selectedDay = elements.mobileCalendarDays.querySelector(
        ".mobile-date-picker__day.is-selected:not(:disabled)"
    );
    const firstAvailableDay = elements.mobileCalendarDays.querySelector(
        ".mobile-date-picker__day:not(:disabled)"
    );
    (selectedDay ?? firstAvailableDay ?? elements.mobileCalendarPrevious).focus();
}


function closeMobileCalendar({ restoreFocus = false } = {}) {
    elements.mobileCalendarPanel.hidden = true;
    elements.mobileCalendarTrigger.setAttribute("aria-expanded", "false");

    if (restoreFocus) {
        elements.mobileCalendarTrigger.focus();
    }
}


function selectMobileCalendarDate(date) {
    if (!availableQuoteDates.has(date)) {
        return;
    }

    elements.quoteDate.value = date;
    applyQuoteDate(date);
    closeMobileCalendar({ restoreFocus: true });
}


function moveMobileCalendarMonth(offset) {
    if (!mobileCalendarMonth) {
        return;
    }

    const nextMonth = new Date(
        mobileCalendarMonth.getFullYear(),
        mobileCalendarMonth.getMonth() + offset,
        1,
        12
    );
    const dates = [...availableQuoteDates].sort();
    const firstMonth = parseISODate(dates[0]);
    const lastMonth = parseISODate(dates[dates.length - 1]);

    if (
        calendarMonthIndex(nextMonth) < calendarMonthIndex(firstMonth) ||
        calendarMonthIndex(nextMonth) > calendarMonthIndex(lastMonth)
    ) {
        return;
    }

    mobileCalendarMonth = nextMonth;
    renderMobileCalendar();
}


function handleMobileCalendarKeydown(event) {
    const dayButton = event.target.closest(".mobile-date-picker__day");
    if (!dayButton || dayButton.disabled) {
        return;
    }

    const offsets = {
        ArrowLeft: -1,
        ArrowRight: 1,
        ArrowUp: -7,
        ArrowDown: 7,
    };

    if (event.key === "PageUp" || event.key === "PageDown") {
        event.preventDefault();
        moveMobileCalendarMonth(event.key === "PageUp" ? -1 : 1);
        const focusTarget = elements.mobileCalendarDays.querySelector(
            ".mobile-date-picker__day.is-selected:not(:disabled), .mobile-date-picker__day:not(:disabled)"
        );
        focusTarget?.focus();
        return;
    }

    const offset = offsets[event.key];
    if (offset === undefined) {
        return;
    }

    event.preventDefault();
    const candidate = parseISODate(dayButton.dataset.date);
    candidate.setDate(candidate.getDate() + offset);
    const direction = Math.sign(offset);
    const availableDates = [...availableQuoteDates].sort();
    const firstAvailableDate = availableDates[0];
    const lastAvailableDate = availableDates[availableDates.length - 1];

    for (let attempt = 0; attempt < 3700; attempt += 1) {
        const candidateValue = toISODate(candidate);
        if (candidateValue < firstAvailableDate || candidateValue > lastAvailableDate) {
            return;
        }
        if (availableQuoteDates.has(candidateValue)) {
            mobileCalendarMonth = parseISODate(candidateValue);
            renderMobileCalendar();
            elements.mobileCalendarDays
                .querySelector(`[data-date="${candidateValue}"]`)
                ?.focus();
            return;
        }

        candidate.setDate(candidate.getDate() + direction);
    }
}


function formatHeaderDateTime(value) {
    if (!value) {
        return { date: "--", time: "" };
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return { date: "--", time: "" };
    }

    const parts = new Intl.DateTimeFormat("es-BO", {
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "America/La_Paz"
    }).formatToParts(date);
    const partValue = type =>
        parts.find(part => part.type === type)?.value ?? "";
    const dayPeriod = partValue("dayPeriod");

    return {
        date: `${partValue("day")}/${partValue("month")}/${partValue("year")}`,
        time: `${partValue("hour")}:${partValue("minute")}` +
            (dayPeriod ? ` ${dayPeriod}` : "")
    };
}


/* =========================================================
   4. DIFFERENCE PRESENTATION
   ========================================================= */

function renderDifference(entity, rateType) {
    const difference = entity.differences[rateType];

    const value = state.display === "money"
        ? difference.money
        : difference.percentage;

    return `
        <span class="entity-rate__difference difference--neutral">
            ${formatDifference(value, state.display)}
        </span>
    `;
}


/* =========================================================
   5. OFFICIAL RATE
   ========================================================= */

function renderOfficialRate() {
    const official = state.data.official;

    elements.officialRate.textContent = formatRate(
        official.official_rate
    );

    setDailyChange(
        document.getElementById("official-daily-change"),
        official.dailyChange,
        "Variación diaria de la cotización oficial del BCB"
    );

    const updatedAt = formatHeaderDateTime(state.data.updatedAt);

    elements.headerUpdatedDate.textContent = updatedAt.date;
    elements.headerUpdatedTime.textContent = updatedAt.time;

    if (state.data.updatedAt) {
        elements.headerUpdatedAt.dateTime = state.data.updatedAt;
    }
}


/* =========================================================
   6. ENTITY CARD
   ========================================================= */

function renderEntityRate(entity, rateType, relevantRate, relevantRateClass) {
    const isRelevant = relevantRate === rateType;
    const isSelectedOperation = state.operation === rateType;
    const label = rateType === "buy" ? "Compra" : "Venta";
    const rateClass = [
        "entity-rate",
        isRelevant ? relevantRateClass : "",
        isSelectedOperation ? "entity-rate--dimmed" : ""
    ].filter(Boolean).join(" ");

    return `
                <div
                    class="${rateClass}"
                    data-rate-type="${rateType}"
                >

                    <span class="entity-rate__label">${label}</span>

                    <span class="entity-rate__value">
                        ${formatRate(entity[rateType])}
                    </span>

                    ${renderDifference(entity, rateType)}

                </div>
    `;
}


function renderEntity(entity, index) {
    if (entity.quoteAvailable === false) {
        return `
            <article class="entity-card entity-card--unavailable" aria-label="Sin cotización guardada para ${escapeHTML(entity.name)}">
                <div class="entity-card__identity">
                    <div class="entity-card__name-row">
                        <span class="entity-card__rank">${index + 1}</span>
                        <div class="entity-card__name-details">
                            <h3 class="entity-card__name">${escapeHTML(entity.name)}</h3>
                            <span class="entity-card__unavailable">Sin cotización para esta fecha</span>
                        </div>
                    </div>
                </div>
                <div class="entity-card__rates" aria-hidden="true">
                    <div class="entity-rate" data-rate-type="buy"><span class="entity-rate__label">Compra</span><span class="entity-rate__value">--</span></div>
                    <div class="entity-rate" data-rate-type="sell"><span class="entity-rate__label">Venta</span><span class="entity-rate__value">--</span></div>
                </div>
            </article>
        `;
    }

    const isBestRate = index === 0;

    const relevantRate = state.operation === "buy"
        ? "sell"
        : "buy";

    const relevantRateClass = relevantRate === "buy"
        ? "entity-rate--buy"
        : "entity-rate--sell";

    const rateOrder = relevantRate === "buy"
        ? ["buy", "sell"]
        : ["sell", "buy"];

    return `
        <article
            class="entity-card${isBestRate ? " entity-card--best" : ""}"
            data-entity-id="${escapeHTML(entity.id)}"
            tabindex="0"
            role="button"
            aria-label="Ver detalles de ${escapeHTML(entity.name)}"
        >

            <div class="entity-card__identity">

                <div class="entity-card__name-row">
                    <span class="entity-card__rank">
                        ${index + 1}
                    </span>

                    <div class="entity-card__name-details">
                        <h3 class="entity-card__name">
                            ${escapeHTML(entity.name)}
                        </h3>
                    </div>
                </div>

            </div>

            <div class="entity-card__rates">

                ${rateOrder
                    .map(rateType =>
                        renderEntityRate(
                            entity,
                            rateType,
                            relevantRate,
                            relevantRateClass
                        )
                    )
                    .join("")}

            </div>

        </article>
    `;
}


/* =========================================================
   7. HTML ESCAPING
   ========================================================= */

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, character => {
        const entities = {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        };

        return entities[character];
    });
}


/* =========================================================
   8. ENTITY LIST
   ========================================================= */

function getRelevantDifference(entity) {
    const relevantRate = state.operation === "buy"
        ? "sell"
        : "buy";

    return entity.differences?.[relevantRate]?.money ?? null;
}


function groupEntitiesByDifference(entities) {
    const groups = [];
    const groupsByDifference = new Map();

    entities.forEach((entity, index) => {
        const difference = getRelevantDifference(entity);
        const key = difference === null
            ? "unavailable"
            : difference.toFixed(2);
        let group = groupsByDifference.get(key);

        if (!group) {
            group = {
                difference,
                entries: []
            };
            groupsByDifference.set(key, group);
            groups.push(group);
        }

        group.entries.push({ entity, index });
    });

    return groups;
}


function renderEntityGroup(group) {
    const title = group.difference === null
        ? "Sin cotización disponible"
        : formatGroupDifference(group.difference);
    const accessibleLabel = group.difference === null
        ? title
        : `Diferencia de ${title} respecto al BCB`;

    return `
        <section class="entity-group" aria-label="${escapeHTML(accessibleLabel)}">
            <h3 class="entity-group__title">${escapeHTML(title)}</h3>
            <div class="entity-group__items">
                ${group.entries
                    .map(({ entity, index }) => renderEntity(entity, index))
                    .join("")}
            </div>
        </section>
    `;
}


function renderEntityList() {
    const sortedEntities = DollarData.sortEntities(
        state.data.entities,
        state.operation
    );

    if (sortedEntities.length === 0) {
        elements.entityItems.innerHTML = `
            <div class="entity-list__loading">
                No hay cotizaciones disponibles.
            </div>
        `;
        elements.entityList.setAttribute("aria-busy", "false");

        return;
    }

    elements.entityItems.innerHTML = groupEntitiesByDifference(sortedEntities)
        .map(group => renderEntityGroup(group))
        .join("");
    elements.entityList.setAttribute("aria-busy", "false");
}


/* =========================================================
   8.1. ENTITY DETAIL MODAL
   ========================================================= */

let activeModal = null;
let activeModalEntity = null;
let previousFocusedElement = null;

const modalTriggers = new Map([
    [elements.calculatorModal, elements.calculatorOpen],
    [elements.officialModal, elements.officialOpen],
]);


function setModalDifference(elementId, value, type, { animate = false } = {}) {
    const element = document.getElementById(elementId);
    const nextText = formatDifference(value, type);
    const changed = element.textContent.trim() !== nextText;
    const becameVisible = element.hidden && type === state.display;

    element.textContent = nextText;
    element.hidden = type !== state.display;

    if (animate && !element.hidden && (changed || becameVisible)) {
        restartDisplayAnimation(element);
    }
}


function setDailyChange(
    element,
    change,
    accessibleLabel,
    { reverseDirection = false, display = "both" } = {}
) {
    const tone = dailyChangeTone(change, reverseDirection);
    const accessibleText = `${accessibleLabel}. ${describeDailyChange(change, display)}`;

    element.className = `${element.className
        .split(" ")
        .filter(className => !className.startsWith("daily-change--"))
        .join(" ")} daily-change--${tone}`;
    element.textContent = formatDailyChange(change, display);
    element.setAttribute("role", "img");
    element.setAttribute("aria-label", accessibleText);
}


function renderEntityUpdateStatus(entity) {
    const element = elements.modalEntityStatus;

    if (!element) {
        return;
    }

    const status = DollarData.getEntityUpdateStatus(
        state.currentData,
        entity.id
    );

    element.textContent = status.label;
    element.classList.toggle("modal__status--updated", status.updated);
    element.classList.toggle("modal__status--stale", !status.updated);
    element.title = status.referenceDate
        ? `Cotización actual del ${formatDate(status.referenceDate)}`
        : "Estado de la cotización actual";
    element.setAttribute(
        "aria-label",
        `Estado de la cotización actual: ${status.label}`
    );
    element.hidden = false;
}


function renderModalDetails(entity, { animateDifferences = false } = {}) {
    const official = state.data.official;

    document.getElementById("modal-entity-name").textContent =
        entity.name;

    renderEntityUpdateStatus(entity);

    const entityDate = document.getElementById("modal-entity-date");

    entityDate.textContent = formatDate(entity.date);
    entityDate.dateTime = entity.date;
    entityDate.setAttribute(
        "aria-label",
        `Fecha de cotización de ${entity.name}: ${formatDate(entity.date)}`
    );

    document.getElementById("modal-buy").textContent =
        `${formatRate(entity.buy)} Bs.`;

    document.getElementById("modal-sell").textContent =
        `${formatRate(entity.sell)} Bs.`;

    document.getElementById("modal-official-rate").textContent =
        `${formatRate(official.official_rate)} Bs.`;

    setDailyChange(
        document.getElementById("modal-buy-daily-change"),
        entity.dailyChanges?.buy,
        `Variación diaria de compra de ${entity.name}`,
        { reverseDirection: true, display: state.display }
    );

    setDailyChange(
        document.getElementById("modal-sell-daily-change"),
        entity.dailyChanges?.sell,
        `Variación diaria de venta de ${entity.name}`,
        { display: state.display }
    );

    setDailyChange(
        document.getElementById("modal-official-daily-change"),
        official.dailyChange,
        "Variación diaria de la cotización oficial del BCB",
        { display: state.display }
    );

    setModalDifference(
        "modal-buy-money",
        entity.differences.buy.money,
        "money",
        { animate: animateDifferences }
    );

    setModalDifference(
        "modal-buy-percentage",
        entity.differences.buy.percentage,
        "percentage",
        { animate: animateDifferences }
    );

    setModalDifference(
        "modal-sell-money",
        entity.differences.sell.money,
        "money",
        { animate: animateDifferences }
    );

    setModalDifference(
        "modal-sell-percentage",
        entity.differences.sell.percentage,
        "percentage",
        { animate: animateDifferences }
    );
}


function openModal(modal) {
    if (!modal) {
        return;
    }

    previousFocusedElement = document.activeElement;
    activeModal = modal;

    modal.hidden = false;
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";

    modalTriggers.get(modal)?.setAttribute("aria-expanded", "true");

    modal.querySelector(".modal__close")?.focus();
}


function closeModal({ restoreFocus = true } = {}) {
    const modal = activeModal;

    if (!modal || modal.hidden) {
        return;
    }

    modal.hidden = true;
    modal.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";

    modalTriggers.get(modal)?.setAttribute("aria-expanded", "false");

    activeModal = null;

    if (restoreFocus && previousFocusedElement) {
        previousFocusedElement.focus();
    }

    previousFocusedElement = null;
}


function closeActiveModal() {
    if (activeModal === elements.modal) {
        closeEntityModal();
    } else if (activeModal === elements.officialModal) {
        closeOfficialModal();
    } else if (activeModal === elements.calculatorModal) {
        closeCalculatorModal();
    }
}


function openEntityModal(entity) {
    if (!entity) {
        return;
    }

    activeModalEntity = entity;

    renderModalDetails(entity);
    openModal(elements.modal);

    loadModalChartData(entity.id);
}


function closeEntityModal({ restoreFocus = true } = {}) {
    if (activeModal !== elements.modal) {
        return;
    }

    closeModal({ restoreFocus });
    activeModalEntity = null;

    chartRequestId++;
    chartState.entity.data = [];

    destroyCharts("entity");
}


function openOfficialModal() {
    if (!state.data) {
        return;
    }

    const official = state.data.official;

    elements.officialModalDate.textContent = formatDate(official.date);
    elements.officialModalDate.dateTime = official.date;

    openModal(elements.officialModal);
    loadOfficialChartData();
}


function closeOfficialModal({ restoreFocus = true } = {}) {
    if (activeModal !== elements.officialModal) {
        return;
    }

    closeModal({ restoreFocus });
    chartRequestId++;
    chartState.official.data = [];

    destroyCharts("official");
}


function openCalculatorFromEntity() {
    if (!activeModalEntity) {
        return;
    }

    const entityId = activeModalEntity.id;

    closeEntityModal({ restoreFocus: false });
    openCalculatorModal(entityId);
    previousFocusedElement = elements.calculatorOpen;
}


function handleModalKeyboard(event) {
    if (!activeModal || activeModal.hidden) {
        return;
    }

    if (event.key === "Escape") {
        closeActiveModal();
        return;
    }

    if (event.key !== "Tab") {
        return;
    }

    const focusableElements = activeModal.querySelectorAll(
        'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
    );

    const focusable = [...focusableElements].filter(
        element => !element.closest("[hidden]")
    );

    if (focusable.length === 0) {
        event.preventDefault();
        return;
    }

    const first = focusable[0];
    const last = focusable[focusable.length - 1];

    if (
        event.shiftKey &&
        document.activeElement === first
    ) {
        event.preventDefault();
        last.focus();

    } else if (
        !event.shiftKey &&
        document.activeElement === last
    ) {
        event.preventDefault();
        first.focus();
    }
}


/* =========================================================
   9. CONTROL BUTTONS
   ========================================================= */

function setModeButtonState(button, active, action) {
    const label = button.textContent.trim();

    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
    button.setAttribute(
        "aria-label",
        active
            ? `${label}: ${action} activa`
            : `${label}: activar ${action}`
    );
}


function updateModeButtons() {
    elements.operationButtons.forEach(button => {
        setModeButtonState(
            button,
            button.dataset.operation === state.operation,
            "operación"
        );
    });

    elements.displayButtons.forEach(button => {
        setModeButtonState(
            button,
            button.dataset.display === state.display,
            "formato"
        );
    });

    elements.operationSwitch.style.setProperty(
        "--switch-index",
        state.operation === "sell" ? "1" : "0"
    );
    elements.displayToggle.style.setProperty(
        "--switch-index",
        state.display === "percentage" ? "1" : "0"
    );
}


function restartDisplayAnimation(element) {
    element.classList.remove("is-display-updated");
    void element.offsetWidth;
    element.classList.add("is-display-updated");
}


function captureDisplayValues() {
    const values = new Map();

    elements.entityItems.querySelectorAll(".entity-rate__difference").forEach(node => {
        const card = node.closest("[data-entity-id]");
        const rate = node.closest("[data-rate-type]");

        if (card && rate) {
            values.set(
                `${card.dataset.entityId}:${rate.dataset.rateType}`,
                node.textContent.trim()
            );
        }
    });

    return values;
}


function animateChangedDisplayValues(previousValues) {
    elements.entityItems.querySelectorAll(".entity-rate__difference").forEach(node => {
        const card = node.closest("[data-entity-id]");
        const rate = node.closest("[data-rate-type]");
        const key = card && rate
            ? `${card.dataset.entityId}:${rate.dataset.rateType}`
            : null;

        if (
            key &&
            previousValues.has(key) &&
            previousValues.get(key) !== node.textContent.trim()
        ) {
            restartDisplayAnimation(node);
        }
    });
}


const REORDER_ANIMATION_MS = 920;
let reorderAnimationTimeout = null;


function clearCardReorderAnimations() {
    if (reorderAnimationTimeout !== null) {
        window.clearTimeout(reorderAnimationTimeout);
        reorderAnimationTimeout = null;
    }

    elements.entityItems.querySelectorAll(".is-reordering").forEach(card => {
        card.classList.remove("is-reordering");
        card.style.transition = "";
        card.style.transform = "";
    });
}


function captureCardPositions() {
    const positions = new Map();

    elements.entityItems.querySelectorAll("[data-entity-id]").forEach(card => {
        positions.set(card.dataset.entityId, card.getBoundingClientRect());
    });

    return positions;
}


function animateCardReorder(previousPositions) {
    if (
        previousPositions.size === 0 ||
        window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
        return;
    }

    const movedCards = [];

    elements.entityItems.querySelectorAll("[data-entity-id]").forEach(card => {
        const previous = previousPositions.get(card.dataset.entityId);

        if (!previous) {
            return;
        }

        const current = card.getBoundingClientRect();
        const dx = previous.left - current.left;
        const dy = previous.top - current.top;

        if (Math.abs(dx) < 1 && Math.abs(dy) < 1) {
            return;
        }

        card.style.transition = "none";
        card.style.transform = `translate(${dx}px, ${dy}px)`;
        card.classList.add("is-reordering");
        movedCards.push(card);
    });

    if (movedCards.length === 0) {
        return;
    }

    // Apply the starting offsets before enabling the transition.
    void elements.entityItems.offsetHeight;

    requestAnimationFrame(() => {
        movedCards.forEach(card => {
            card.style.transition =
                `transform ${REORDER_ANIMATION_MS}ms cubic-bezier(.2,.8,.2,1)`;
            card.style.transform = "translate(0, 0)";
        });
    });

    reorderAnimationTimeout = window.setTimeout(() => {
        movedCards.forEach(card => {
            card.classList.remove("is-reordering");
            card.style.transition = "";
            card.style.transform = "";
        });
        reorderAnimationTimeout = null;
    }, REORDER_ANIMATION_MS + 60);
}


let rateReorderAnimationTimeout = null;


function clearRateReorderAnimations() {
    if (rateReorderAnimationTimeout !== null) {
        window.clearTimeout(rateReorderAnimationTimeout);
        rateReorderAnimationTimeout = null;
    }

    elements.entityItems
        .querySelectorAll(".entity-rate.is-rate-reordering")
        .forEach(rate => {
            rate.classList.remove("is-rate-reordering");
            rate.style.transition = "";
            rate.style.transform = "";
        });
}


function captureRatePositions() {
    const positions = new Map();

    elements.entityItems
        .querySelectorAll("[data-entity-id] .entity-rate[data-rate-type]")
        .forEach(rate => {
            const card = rate.closest("[data-entity-id]");

            if (!card) {
                return;
            }

            positions.set(
                `${card.dataset.entityId}:${rate.dataset.rateType}`,
                rate.getBoundingClientRect()
            );
        });

    return positions;
}


function animateRateReorder(previousPositions) {
    if (
        previousPositions.size === 0 ||
        window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
        return;
    }

    const movedRates = [];

    elements.entityItems
        .querySelectorAll("[data-entity-id] .entity-rate[data-rate-type]")
        .forEach(rate => {
            const card = rate.closest("[data-entity-id]");

            if (!card) {
                return;
            }

            const previous = previousPositions.get(
                `${card.dataset.entityId}:${rate.dataset.rateType}`
            );

            if (!previous) {
                return;
            }

            const current = rate.getBoundingClientRect();
            const dx = previous.left - current.left;

            if (Math.abs(dx) < 1) {
                return;
            }

            rate.style.transition = "none";
            rate.style.transform = `translateX(${dx}px)`;
            rate.classList.add("is-rate-reordering");
            movedRates.push(rate);
        });

    if (movedRates.length === 0) {
        return;
    }

    // Apply the starting offsets before enabling the transition.
    void elements.entityItems.offsetHeight;

    requestAnimationFrame(() => {
        movedRates.forEach(rate => {
            rate.style.transition =
                `transform ${REORDER_ANIMATION_MS}ms cubic-bezier(.2,.8,.2,1)`;
            rate.style.transform = "translateX(0)";
        });
    });

    rateReorderAnimationTimeout = window.setTimeout(() => {
        movedRates.forEach(rate => {
            rate.classList.remove("is-rate-reordering");
            rate.style.transition = "";
            rate.style.transform = "";
        });
        rateReorderAnimationTimeout = null;
    }, REORDER_ANIMATION_MS + 60);
}


function handleOperationChange(operation) {
    if (!["buy", "sell"].includes(operation)) {
        return;
    }

    clearCardReorderAnimations();
    clearRateReorderAnimations();
    const previousPositions = captureCardPositions();
    const previousRatePositions = captureRatePositions();

    state.operation = operation;
    updateModeButtons();

    if (state.data) {
        renderEntityList();
        animateCardReorder(previousPositions);
        animateRateReorder(previousRatePositions);
    }
}


function bindModeButtons(buttons, modeKey, handler) {
    buttons.forEach(button => {
        button.addEventListener("click", () => handler(button.dataset[modeKey]));
    });
}


function handleDisplayChange(display) {
    if (!["money", "percentage"].includes(display)) {
        return;
    }

    const previousValues = captureDisplayValues();

    state.display = display;
    updateModeButtons();

    if (state.data) {
        renderEntityList();
        animateChangedDisplayValues(previousValues);

        if (activeModal === elements.modal && activeModalEntity) {
            renderModalDetails(activeModalEntity, {
                animateDifferences: true,
            });
        }
    }
}


function applyQuoteDate(selectedDate) {
    if (!state.currentData) {
        return;
    }

    if (!selectedDate) {
        elements.quoteDate.value = state.data.selectedDate;
        updateMobileCalendarSelection(state.data.selectedDate);
        return;
    }

    const selectedData = availableQuoteDates.has(selectedDate)
        ? selectedDate === state.currentData.official.date
            ? state.currentData
            : DollarData.selectDashboardDate(state.currentData, selectedDate)
        : null;

    if (!selectedData) {
        elements.quoteDateStatus.textContent =
            `No hay una cotización oficial guardada para ${formatDate(selectedDate)}.`;
        elements.quoteDate.value = state.data.selectedDate ?? state.currentData.official.date;
        updateMobileCalendarSelection(elements.quoteDate.value);
        return;
    }

    clearCardReorderAnimations();
    clearRateReorderAnimations();
    const previousPositions = captureCardPositions();

    elements.quoteDateStatus.textContent = "";
    elements.quoteDate.value = selectedDate;
    updateMobileCalendarSelection(selectedDate);
    state.data = selectedData;
    renderOfficialRate();
    renderEntityList();
    animateCardReorder(previousPositions);
}


function handleQuoteDateChange(event) {
    applyQuoteDate(event.currentTarget.value);
}


/* =========================================================
   10. LOADING AND ERROR STATES
   ========================================================= */

/* =========================================================
    9.1. CALCULATOR MODAL (Calcular / Comparar)
    ========================================================= */

const calculatorState = {
    mode: "calculate",
    operation: "buy",
    primaryId: "",
    compareId: "",
};


function formatCalculatorAmount(value) {
    return Number.isFinite(value)
        ? `${numberFormatter.format(value)} USD`
        : "-- USD";
}


function formatCalculatorMoney(value) {
    return Number.isFinite(value)
        ? `${numberFormatter.format(value)} Bs.`
        : "-- Bs.";
}


function formatCalculatorSignedMoney(value) {
    if (!Number.isFinite(value)) {
        return "-- Bs.";
    }

    const sign = value > 0 ? "+" : value < 0 ? "−" : "";

    return `${sign}${numberFormatter.format(Math.abs(value))} Bs.`;
}


function formatCalculatorSignedPercent(value) {
    if (!Number.isFinite(value)) {
        return "--%";
    }

    const sign = value > 0 ? "+" : value < 0 ? "−" : "";

    return `${sign}${Math.abs(value).toFixed(2)}%`;
}


function getCalculatorEntities() {
    return state.currentData?.entities.filter(
        entity => entity.quoteAvailable !== false
    ) ?? [];
}


function getCalculatorEntity(entityId) {
    return getCalculatorEntities().find(
        entity => entity.id === entityId
    ) ?? null;
}


function normalizeCalculatorAmount(rawValue) {
    const value = rawValue.replace(/,/g, ".").replace(/[^\d.]/g, "");
    if (!value) {
        return "";
    }

    const [integerPart = "", ...decimalParts] = value.split(".");
    const hasDecimalSeparator = value.includes(".");
    const normalizedInteger = integerPart.replace(/^0+(?=\d)/, "") || (integerPart ? "0" : "");

    if (!hasDecimalSeparator) {
        return normalizedInteger;
    }

    const decimals = decimalParts.join("").slice(0, 2);
    return `${normalizedInteger || "0"}.${decimals}`;
}


function parseCalculatorAmount() {
    const rawValue = normalizeCalculatorAmount(elements.calculatorAmount.value.trim());

    if (!/^(?:0|[1-9]\d*)(?:\.\d{0,2})?$/.test(rawValue)) {
        return null;
    }

    const amount = Number(rawValue);

    return Number.isFinite(amount) && amount >= 0 ? amount : null;
}


function calculatorRateKey() {
    return calculatorState.operation === "buy" ? "sell" : "buy";
}


function calculatorRateName() {
    return calculatorState.operation === "buy" ? "venta" : "compra";
}


function calculatorOperationPhrase() {
    return calculatorState.operation === "buy" ? "comprar" : "vender";
}


function updateCalculatorSwitch(switchElement, index) {
    switchElement?.style.setProperty("--switch-index", String(index));
}


function updateCalculatorControls() {
    elements.calculatorModeButtons.forEach(button => {
        setModeButtonState(
            button,
            button.dataset.calculatorMode === calculatorState.mode,
            "herramienta"
        );
    });

    elements.calculatorOperationButtons.forEach(button => {
        setModeButtonState(
            button,
            button.dataset.calculatorOperation === calculatorState.operation,
            "operación"
        );
    });

    updateCalculatorSwitch(
        elements.calculatorModeSwitch,
        calculatorState.mode === "compare" ? 1 : 0
    );
    updateCalculatorSwitch(
        elements.calculatorOperationSwitch,
        calculatorState.operation === "sell" ? 1 : 0
    );

    elements.calculatorCompareField.hidden =
        calculatorState.mode !== "compare";
    elements.calculatorEntityLabel.textContent =
        calculatorState.mode === "compare"
            ? "Banco principal"
            : "Entidad";
    updateCalculatorDuplicateOptions();
}


function updateCalculatorDuplicateOptions() {
    const comparing = calculatorState.mode === "compare";

    [...elements.calculatorPrimarySelect.options].forEach(option => {
        option.disabled = false;
    });

    [...elements.calculatorCompareSelect.options].forEach(option => {
        option.disabled =
            comparing &&
            Boolean(option.value) &&
            option.value === calculatorState.primaryId;
    });
}


function createCalculatorOptions(entities, placeholder) {
    return [
        new Option(placeholder, ""),
        ...entities.map(
            entity => new Option(entity.name, entity.id)
        ),
    ];
}


function renderCalculatorEntityOptions(requestedEntityId = null) {
    const entities = getCalculatorEntities();

    elements.calculatorPrimarySelect.replaceChildren(
        ...createCalculatorOptions(entities, "Selecciona una entidad")
    );
    elements.calculatorCompareSelect.replaceChildren(
        ...createCalculatorOptions(entities, "Selecciona otra entidad")
    );

    calculatorState.primaryId = entities.some(
        entity => entity.id === requestedEntityId
    )
        ? requestedEntityId
        : entities[0]?.id ?? "";
    calculatorState.compareId =
        entities.find(entity => entity.id !== calculatorState.primaryId)?.id
        ?? "";

    elements.calculatorPrimarySelect.value = calculatorState.primaryId;
    elements.calculatorCompareSelect.value = calculatorState.compareId;
    updateCalculatorDuplicateOptions();
}


function setCalculatorMode(mode) {
    if (!["calculate", "compare"].includes(mode)) {
        return;
    }

    calculatorState.mode = mode;

    if (
        calculatorState.mode === "compare" &&
        calculatorState.primaryId &&
        calculatorState.primaryId === calculatorState.compareId
    ) {
        const alternative = getCalculatorEntities().find(
            entity => entity.id !== calculatorState.primaryId
        );
        calculatorState.compareId = alternative?.id ?? "";
        elements.calculatorCompareSelect.value = calculatorState.compareId;
    }

    updateCalculatorControls();
    renderCalculator();
}


function setCalculatorOperation(operation) {
    if (!["buy", "sell"].includes(operation)) {
        return;
    }

    calculatorState.operation = operation;
    updateCalculatorControls();
    renderCalculator();
}


function createCalculatorTitle({ actionLabel, amountLabel, entityName, entityTone = "base" }) {
    const heading = document.createElement("h3");
    heading.className = "calculation-card__title";

    heading.append(document.createTextNode(`${actionLabel} `));

    const amount = document.createElement("span");
    amount.className = "calculation-card__amount";
    amount.textContent = amountLabel;

    const middle = document.createTextNode(" con ");

    const entity = document.createElement("span");
    entity.className = `calculation-card__entity is-${entityTone}`;
    entity.textContent = entityName;

    heading.append(amount, middle, entity);
    return heading;
}


function createCalculatorCard({
    eyebrow = "",
    title,
    titleNode = null,
    value,
    formula,
    note = "",
    tone = "neutral",
    category = "featured",
    featured = false,
    placeholder = false
}) {
    const card = document.createElement("article");
    card.className =
        `calculation-card calculation-card--${category}` +
        `${featured ? " calculation-card--featured" : ""}` +
        `${placeholder ? " is-placeholder" : ""}`;

    if (eyebrow) {
        const eyebrowElement = document.createElement("p");
        eyebrowElement.className = "calculation-card__category";
        eyebrowElement.textContent = eyebrow;
        card.append(eyebrowElement);
    }

    const heading = titleNode || document.createElement("h3");
    if (!titleNode) {
        heading.textContent = title;
    }

    const number = document.createElement("strong");
    number.className = `calculation-card__value is-${tone}`;
    number.textContent = value;

    const explanation = document.createElement("p");
    explanation.className = "calculation-card__formula";
    explanation.textContent = formula;

    card.append(heading, number, explanation);

    if (note) {
        const noteElement = document.createElement("p");
        noteElement.className = "calculation-card__note";
        noteElement.textContent = note;
        card.append(noteElement);
    }

    return card;
}


function renderCalculatorEmptyResult(message = "") {
    elements.calculatorDetails.replaceChildren();
    elements.calculatorHeading.hidden = true;
    elements.calculatorStatus.textContent = message;
}


function renderCalculator() {
    if (!state.currentData) {
        return;
    }

    const amount = parseCalculatorAmount();
    const primary = getCalculatorEntity(calculatorState.primaryId);
    const comparing = calculatorState.mode === "compare";
    const compared = comparing ? getCalculatorEntity(calculatorState.compareId) : null;
    const hasAmount = amount !== null;
    const actionLabel = calculatorState.operation === "buy" ? "Comprar" : "Vender";

    elements.calculatorAmount.setAttribute("aria-invalid", "false");
    elements.calculatorStatus.textContent = "";
    elements.calculatorHeading.hidden = false;
    elements.calculatorHeading.textContent = comparing ? "Comparar" : actionLabel;
    elements.calculatorDetails.classList.toggle("is-single", !comparing);

    const amountLabel = hasAmount ? formatCalculatorAmount(amount) : "0.00 USD";
    const primaryName = primary?.name ?? "Selecciona una entidad";
    const comparedName = compared?.name ?? "Selecciona otra entidad";
    const rateKey = calculatorRateKey();
    const primaryRate = primary?.[rateKey];
    const comparedRate = compared?.[rateKey];
    const primaryTotal = hasAmount && Number.isFinite(primaryRate) ? amount * primaryRate : null;
    const comparedTotal = hasAmount && Number.isFinite(comparedRate) ? amount * comparedRate : null;
    const placeholderValue = "—";
    const placeholderFormula = "USD 0.00 × Bs. —";

    if (!comparing) {
        elements.calculatorDetails.replaceChildren(
            createCalculatorCard({
                category: "base",
                titleNode: createCalculatorTitle({
                    actionLabel,
                    amountLabel,
                    entityName: primaryName,
                    entityTone: "base",
                }),
                value: primaryTotal === null ? placeholderValue : formatCalculatorMoney(primaryTotal),
                formula: primaryTotal === null
                    ? placeholderFormula
                    : `${formatCalculatorAmount(amount)} × ${formatCalculatorMoney(primaryRate)}`,
                placeholder: primaryTotal === null,
                featured: true,
            })
        );
        return;
    }

    const difference = (primaryTotal !== null && comparedTotal !== null)
        ? comparedTotal - primaryTotal
        : null;
    const differencePercent = (difference !== null && primaryTotal)
        ? difference / primaryTotal * 100
        : null;
    const buying = calculatorState.operation === "buy";
    const sameResult = difference !== null && Math.abs(difference) < 0.005;
    const favorable = difference !== null && (buying ? difference < 0 : difference > 0);
    const diffTone = difference === null || sameResult
        ? "neutral"
        : favorable ? "positive" : "negative";

    const differenceCard = createCalculatorCard({
        title: "Diferencia",
        value: difference === null ? placeholderValue : formatCalculatorSignedMoney(difference),
        formula: difference === null
            ? "Bs. — − Bs. —"
            : `${formatCalculatorMoney(comparedTotal)} (${compared.name}) − ${formatCalculatorMoney(primaryTotal)} (${primary.name})`,
        tone: diffTone,
        category: "featured",
        featured: true,
        placeholder: difference === null,
    });

    const percent = document.createElement("p");
    percent.className = `calculation-card__percent is-${diffTone}`;
    percent.textContent = differencePercent === null
        ? "—%"
        : formatCalculatorSignedPercent(differencePercent);
    differenceCard.querySelector(".calculation-card__value")?.after(percent);

    elements.calculatorDetails.replaceChildren(
        differenceCard,
        createCalculatorCard({
            category: "base",
            title: primaryName,
            value: primaryTotal === null ? placeholderValue : formatCalculatorMoney(primaryTotal),
            formula: primaryTotal === null
                ? placeholderFormula
                : `${formatCalculatorAmount(amount)} × ${formatCalculatorMoney(primaryRate)}`,
            tone: "base",
            placeholder: primaryTotal === null,
        }),
        createCalculatorCard({
            category: "compare",
            title: comparedName,
            value: comparedTotal === null ? placeholderValue : formatCalculatorMoney(comparedTotal),
            formula: comparedTotal === null
                ? placeholderFormula
                : `${formatCalculatorAmount(amount)} × ${formatCalculatorMoney(comparedRate)}`,
            tone: "compare",
            placeholder: comparedTotal === null,
        })
    );
}


function openCalculatorModal(entityId = null) {
    if (!state.currentData) {
        updateCalculatorControls();
        elements.calculatorStatus.textContent =
            "No hay cotizaciones disponibles para calcular.";
        openModal(elements.calculatorModal);
        return;
    }

    calculatorState.mode = "calculate";
    calculatorState.operation = state.operation;
    elements.calculatorAmount.value = "";
    elements.calculatorAmount.removeAttribute("aria-invalid");
    elements.calculatorDetails.replaceChildren();
    elements.calculatorHeading.hidden = true;
    elements.calculatorStatus.textContent = "";

    renderCalculatorEntityOptions(entityId);
    updateCalculatorControls();
    openModal(elements.calculatorModal);
    renderCalculator();
}


function openCompareModal(entityId = null) {
    openCalculatorModal(entityId);
}


function closeCalculatorModal({ restoreFocus = true } = {}) {
    if (activeModal !== elements.calculatorModal) {
        return;
    }

    closeModal({ restoreFocus });

    elements.calculatorAmount.value = "";
    elements.calculatorAmount.removeAttribute("aria-invalid");
    elements.calculatorDetails.replaceChildren();
    elements.calculatorHeading.hidden = true;
    elements.calculatorStatus.textContent = "";
    elements.calculatorPrimarySelect.replaceChildren();
    elements.calculatorCompareSelect.replaceChildren();

    calculatorState.mode = "calculate";
    calculatorState.operation = "buy";
    calculatorState.primaryId = "";
    calculatorState.compareId = "";
    updateCalculatorControls();
}


function renderLoadingState() {
    elements.entityList.setAttribute("aria-busy", "true");
    elements.entityItems.innerHTML = `
        <div class="entity-list__loading">
            Cargando cotizaciones...
        </div>
    `;
}


function renderErrorState(error) {
    console.error("Dashboard loading error:", error);
    elements.entityList.setAttribute("aria-busy", "false");

    elements.entityItems.innerHTML = `
        <div class="entity-list__loading">
            <div class="entity-list__error">

                <p>
                    No fue posible cargar las cotizaciones.
                </p>

                <button
                    type="button"
                    class="entity-list__retry"
                    data-action="retry"
                >
                    Intentar nuevamente
                </button>

            </div>
        </div>
    `;
}


/* =========================================================
   11. DASHBOARD INITIALIZATION
   ========================================================= */

async function initializeDashboard() {
    if (state.isLoading) {
        return;
    }

    state.isLoading = true;

    renderLoadingState();

    try {
        state.currentData = await DollarData.loadDashboardData();
        state.data = state.currentData;

        const availableDates = state.currentData.availableDates;
        availableQuoteDates = new Set(availableDates);
        elements.quoteDate.min = availableDates[0] ?? state.currentData.official.date;
        elements.quoteDate.max = state.currentData.official.date;
        elements.quoteDate.value = state.currentData.official.date;
        mobileCalendarMonth = parseISODate(state.currentData.official.date);
        updateMobileCalendarSelection(state.currentData.official.date);
        renderMobileCalendar();

        renderOfficialRate();
        renderEntityList();

    } catch (error) {
        state.data = null;
        state.currentData = null;

        renderErrorState(error);

    } finally {
        state.isLoading = false;
    }
}


/* =========================================================
   12. EVENT LISTENERS
   ========================================================= */

function initializeEventListeners() {

    bindModeButtons(
        elements.operationButtons,
        "operation",
        handleOperationChange
    );
    bindModeButtons(
        elements.displayButtons,
        "display",
        handleDisplayChange
    );

    elements.calculatorOpen.addEventListener("click", () => {
        openCalculatorModal();
    });

    elements.officialOpen.addEventListener("click", openOfficialModal);

    elements.quoteDate.addEventListener("change", handleQuoteDateChange);
    elements.mobileCalendarTrigger.addEventListener("click", () => {
        if (elements.mobileCalendarPanel.hidden) {
            openMobileCalendar();
        } else {
            closeMobileCalendar();
        }
    });
    elements.mobileCalendarPrevious.addEventListener("click", () => {
        moveMobileCalendarMonth(-1);
    });
    elements.mobileCalendarNext.addEventListener("click", () => {
        moveMobileCalendarMonth(1);
    });
    elements.mobileCalendarDays.addEventListener(
        "keydown",
        handleMobileCalendarKeydown
    );
    document.addEventListener("click", event => {
        if (
            !elements.mobileCalendarPanel.hidden &&
            !elements.mobileCalendar.contains(event.target)
        ) {
            closeMobileCalendar();
        }
    });
    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && !elements.mobileCalendarPanel.hidden) {
            closeMobileCalendar({ restoreFocus: true });
        }
    });

    elements.entityList.addEventListener("click", event => {
        const retryButton = event.target.closest(
            '[data-action="retry"]'
        );

        if (retryButton) {
            initializeDashboard();
        }
    });

    elements.entityList.addEventListener("click", event => {
        const card = event.target.closest("[data-entity-id]");

        if (!card || !state.data) {
            return;
        }

        const entity = state.data.entities.find(
            item => item.id === card.dataset.entityId
        );

        openEntityModal(entity);
    });

    elements.entityList.addEventListener("keydown", event => {
        if (
            event.key !== "Enter" &&
            event.key !== " "
        ) {
            return;
        }

        const card = event.target.closest("[data-entity-id]");

        if (!card || !state.data) {
            return;
        }

        event.preventDefault();

        const entity = state.data.entities.find(
            item => item.id === card.dataset.entityId
        );

        openEntityModal(entity);
    });

    elements.modalClose.addEventListener(
        "click",
        closeActiveModal
    );

    elements.calculatorModal.querySelector(".modal__close").addEventListener(
        "click",
        closeActiveModal
    );

    elements.officialModalClose.addEventListener(
        "click",
        closeActiveModal
    );

    [elements.modal, elements.officialModal, elements.calculatorModal].forEach(modal => {
        modal.addEventListener("click", event => {
            if (event.target.matches("[data-modal-close]")) {
                closeActiveModal();
            }
        });
    });

    elements.modalCalculate.addEventListener(
        "click",
        openCalculatorFromEntity
    );

    elements.calculatorModeButtons.forEach(button => {
        button.addEventListener("click", () => {
            setCalculatorMode(button.dataset.calculatorMode);
        });
    });

    elements.calculatorOperationButtons.forEach(button => {
        button.addEventListener("click", () => {
            setCalculatorOperation(button.dataset.calculatorOperation);
        });
    });

    elements.calculatorAmount.addEventListener("input", event => {
        const normalized = normalizeCalculatorAmount(event.target.value);
        if (event.target.value !== normalized) {
            event.target.value = normalized;
        }
        renderCalculator();
    });

    [
        elements.calculatorPrimarySelect,
        elements.calculatorCompareSelect,
    ].forEach((select, index) => {
        select.addEventListener("change", () => {
            if (index === 0) {
                calculatorState.primaryId = select.value;
            } else {
                calculatorState.compareId = select.value;
            }

            updateCalculatorDuplicateOptions();
            renderCalculator();
        });
    });

    document.addEventListener(
        "keydown",
        handleModalKeyboard
    );

    initializeChartPeriodButtons();
}


/* =========================================================
   12.1. CHART PERIOD FILTERING
   ========================================================= */

function filterChartData(records, period) {
    if (period === "all" || records.length === 0) {
        return records;
    }

    const daysByPeriod = {
        "7d": 7,
        "30d": 30,
        "90d": 90,
        "6mo": 183,
        "1y": 365,
    };

    const days = daysByPeriod[period];

    if (!days) {
        return records;
    }

    const latestDate = new Date(
        `${records[records.length - 1].date}T12:00:00`
    );

    if (Number.isNaN(latestDate.getTime())) {
        return records;
    }

    const cutoffDate = new Date(latestDate);

    // Inclusive range: 7 calendar days means today + 6 previous days.
    cutoffDate.setDate(cutoffDate.getDate() - (days - 1));

    const cutoff = cutoffDate.toISOString().slice(0, 10);

    return records.filter(record => record.date >= cutoff);
}


/* =========================================================
   12.2. CHART INSTANCE MANAGEMENT
   ========================================================= */

function destroyCharts(scope = "entity") {
    const context = chartState[scope];

    Object.values(context.instances).forEach(chart => {
        if (chart) {
            chart.destroy();
        }
    });

    context.instances = createChartInstances();
}


/* =========================================================
   12.3. CHART FORMATTERS AND OPTIONS
   ========================================================= */

function formatChartDate(value) {
    const date = new Date(`${value}T12:00:00`);

    if (Number.isNaN(date.getTime())) {
        return value;
    }

    return new Intl.DateTimeFormat("es-BO", {
        day: "2-digit",
        month: "short",
        timeZone: "America/La_Paz",
    }).format(date);
}


function createChartOptions() {
    return {
        responsive: true,
        maintainAspectRatio: false,

        interaction: {
            mode: "index",
            intersect: false,
        },

        plugins: {
            legend: {
                position: "bottom",

                labels: {
                    color: "#a0aec0",
                    usePointStyle: true,
                    padding: 18,
                },
            },
        },

        scales: {
            x: {
                ticks: {
                    color: "#718096",
                    maxRotation: 0,
                    autoSkip: true,
                },

                grid: {
                    color: "rgba(113, 128, 150, 0.12)",
                },
            },

            y: {
                ticks: {
                    color: "#718096",
                },

                grid: {
                    color: "rgba(113, 128, 150, 0.12)",
                },
            },
        },
    };
}


function createLineDataset(label, data, color) {
    return {
        label,
        data,

        borderColor: color,
        backgroundColor: color,

        borderWidth: 2,

        pointRadius: 3,
        pointHoverRadius: 6,

        tension: 0.2,
        spanGaps: false,
    };
}


function hasNumericValue(value) {
    return (
        value !== null &&
        value !== undefined &&
        Number.isFinite(Number(value))
    );
}


function getChartDatasets(scope, filteredData) {
    if (scope === "official") {
        const dailyChangeValues = key => filteredData.map(record =>
            record.dailyChange?.[key] ?? null
        );

        return {
            rates: [
                createLineDataset(
                    "BCB oficial",
                    filteredData.map(record =>
                        record.officialRate ?? null
                    ),
                    "#8797f5"
                ),
            ],

            money: [
                createLineDataset(
                    "Variación diaria",
                    dailyChangeValues("money"),
                    "#8797f5"
                ),
            ],

            percentage: [
                createLineDataset(
                    "Variación diaria",
                    dailyChangeValues("percentage"),
                    "#8797f5"
                ),
            ],
        };
    }

    return {
        rates: [
            createLineDataset(
                "BCB oficial",
                filteredData.map(record => record.officialRate ?? null),
                "#8797f5"
            ),

            createLineDataset(
                "Compra",
                filteredData.map(record => record.buy ?? null),
                "#42d6a0"
            ),

            createLineDataset(
                "Venta",
                filteredData.map(record => record.sell ?? null),
                "#f17d83"
            ),
        ],

        money: [
            createLineDataset(
                "Compra",
                filteredData.map(record =>
                    record.buyDifference?.money ?? null
                ),
                "#42d6a0"
            ),

            createLineDataset(
                "Venta",
                filteredData.map(record =>
                    record.sellDifference?.money ?? null
                ),
                "#f17d83"
            ),
        ],

        percentage: [
            createLineDataset(
                "Compra",
                filteredData.map(record =>
                    record.buyDifference?.percentage ?? null
                ),
                "#42d6a0"
            ),

            createLineDataset(
                "Venta",
                filteredData.map(record =>
                    record.sellDifference?.percentage ?? null
                ),
                "#f17d83"
            ),
        ],
    };
}


/* =========================================================
   12.4. CHART PERIOD BUTTON STATES
   ========================================================= */

function updateChartPeriodButtons(selectedPeriod, scope = "entity") {
    chartState[scope].periodButtons.forEach(button => {
        const isActive =
            button.dataset.period === selectedPeriod;

        button.classList.toggle("is-active", isActive);

        button.setAttribute(
            "aria-pressed",
            String(isActive)
        );
    });
}


/* =========================================================
   12.5. HISTORICAL CHART RENDERING
   ========================================================= */

function renderHistoricalCharts(scope = "entity") {
    const context = chartState[scope];
    const status = context.status;

    const filteredData = filterChartData(
        context.data,
        context.period
    );

    destroyCharts(scope);

    if (filteredData.length === 0) {
        status.textContent =
            "No hay registros históricos disponibles para este período.";

        return;
    }

    const hasRateData = filteredData.some(record =>
        hasNumericValue(record.officialRate) ||
        hasNumericValue(record.buy) ||
        hasNumericValue(record.sell)
    );

    if (!hasRateData) {
        status.textContent = "No hay cotizaciones disponibles.";
        return;
    }

    if (typeof Chart === "undefined") {
        status.textContent =
            "No se pudo cargar la biblioteca de gráficos.";

        console.error("Chart.js is not available.");

        return;
    }

    const labels = filteredData.map(record =>
        formatChartDate(record.date)
    );

    status.textContent =
        `${filteredData.length} registros disponibles en este período.`;

    const datasetsByChart = getChartDatasets(scope, filteredData);

    Object.entries(datasetsByChart).forEach(([key, datasets]) => {
        context.instances[key] = new Chart(context.canvases[key], {
            type: "line",

            data: {
                labels,
                datasets,
            },

            options: createChartOptions(),
        });
    });
}


/* =========================================================
   12.6. HISTORICAL DATA LOADING
   ========================================================= */

async function loadChartData(scope, loader) {
    const requestId = ++chartRequestId;
    const context = chartState[scope];

    context.status.textContent = "Cargando historial...";
    context.data = [];

    destroyCharts(scope);

    try {
        const records = await loader();

        // Ignore responses from a chart that is no longer selected.
        if (requestId !== chartRequestId) {
            return;
        }

        context.data = records;
        context.period = "all";

        updateChartPeriodButtons("all", scope);

        renderHistoricalCharts(scope);

    } catch (error) {
        if (requestId !== chartRequestId) {
            return;
        }

        context.status.textContent = "No se pudo cargar el historial.";

        console.error("Historical charts error:", error);
    }
}


function loadModalChartData(entityId) {
    return loadChartData(
        "entity",
        () => DollarData.loadEntityChartData(entityId)
    );
}


function loadOfficialChartData() {
    return loadChartData(
        "official",
        () => DollarData.loadOfficialChartData()
    );
}


/* =========================================================
   12.7. CHART PERIOD EVENT LISTENERS
   ========================================================= */

function initializeChartPeriodButtons() {
    Object.entries(chartState).forEach(([scope, context]) => {
        context.periodButtons.forEach(button => {
            button.addEventListener("click", () => {
                const selectedPeriod = button.dataset.period;

                context.period = selectedPeriod;

                updateChartPeriodButtons(selectedPeriod, scope);

                renderHistoricalCharts(scope);
            });
        });

        updateChartPeriodButtons(context.period, scope);
    });
}


/* =========================================================
   13. APPLICATION START
   ========================================================= */

function initializeApp() {
    initializeEventListeners();
    updateModeButtons();
    initializeDashboard();
}


document.addEventListener(
    "DOMContentLoaded",
    initializeApp,
    { once: true }
);
