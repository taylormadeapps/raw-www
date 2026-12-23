'use strict';

// RAW owns this file. The MPC and TayPE sites serve identical local copies.
(() => {
    if (typeof siteIsNavigating !== 'undefined' && siteIsNavigating) return;

    const group = document.querySelector('.checkout-currencies');
    if (!group) return;
    // Regional discounts can also be flat amounts. Only these offers use launch copy.
    const launchNames = {
        harmonculus: 'Early Access (future standard price)',
        laforge: 'Launch price',
    };
    const offers = Array.from(document.querySelectorAll('.checkout-actions'), actions => {
        const scope = actions.closest('[data-checkout-product]') || document;
        const description = scope.querySelector('[data-checkout-price]');
        const links = Array.from(actions.querySelectorAll('a'), link => ({
            link, currency: new URL(link.href).searchParams.get('currency'), label: link.textContent,
        }));
        const checkout = new URL(links[0].link.href);
        return { actions, description, links, checkout, initial: description.textContent,
                 productId: checkout.pathname.split('/').pop() };
    });
    if (!offers.length) return;
    // The product page identifies structured offers by SKU, regardless of card order.
    const schema = document.querySelector('script[data-checkout-schema]');
    const choices = Array.from(group.querySelectorAll('input'));
    let chosen = false;
    let products = [];
    let promotion;
    let banner;
    let requestedBanner;
    let widget;
    let loading = true;

    function regionalPromotion(store) {
        // The embedded storefront enables all placements together. Never opt
        // the page into a popup or an unrelated campaign alongside this one.
        if (store.taxMode !== 'Inclusive' || !Array.isArray(store.promotions)) return;
        const visible = store.promotions.filter(p => Array.isArray(p?.display) && p.display.length);
        const [sale] = visible;
        if (visible.length !== 1 || sale.display.length !== 1 || sale.display[0] !== 'Banner' || !sale.id) return;
        const discount = sale.discount;
        if (discount?.type !== 'PercentageOffDiscount' || discount.promotionId !== sale.id) return;
        // Check the published heading against the rate before letting Moonbase display it.
        const tier = [0.2, 0.4, 0.6].indexOf(discount.percentage) + 1;
        if (tier && sale.name === 'Regional pricing: ' + discount.percentage * 100 + '% off')
            return { id: sale.id, tier };
    }

    function matchesPrice({ productId }, currency) {
        const variation = variationFor(productId);
        const amount = variation?.price?.[currency];
        const standard = variation?.originalPrice?.[currency];
        const discount = variation?.discount;
        if (!variation?.hasDiscount || !discount || !Number.isFinite(amount) || amount <= 0 ||
            !Number.isFinite(standard) || standard <= amount) return false;
        if (discount.promotionId) return discount.promotionId === promotion.id;
        // During launch, the corresponding regional flat offer wins instead.
        const name = productId === 'harmonculus' ? 'Early Access' : productId === 'laforge' ? 'Launch price' : null;
        return name && discount.type === 'FlatAmountOffDiscount' &&
            discount.name === name + ' · Regional tier ' + promotion.tier;
    }

    async function renderBanner(currency) {
        const id = promotion && offers.every(offer => matchesPrice(offer, currency)) ? promotion.id : undefined;
        if (requestedBanner === id) return;
        requestedBanner = id;
        if (banner) banner.hidden = true;
        try {
            if (widget) widget.configure({ promotions: { enabled: false } });
            if (!id) return;
            if (!banner) {
                banner = document.createElement('div');
                banner.hidden = true;
                banner.dataset.moonbasePromotion = '';
                // Moonbase supplies the same English campaign on every locale.
                banner.lang = 'en';
                banner.dir = 'auto';
                // Keep the banner above the whole row, outside both flex layouts.
                const row = group.closest('.guide-actions') || group.closest('.checkout-actions') || group;
                row.before(banner);
            }
            const { storefront } = await import('./storefront.js');
            const sdk = await storefront;
            if (requestedBanner !== id) return;
            if (!widget) {
                widget = sdk;
                widget.on?.('promotion-shown', ({ promotion: shown, surface }) => {
                    // The widget can have an older country cached than the price feed.
                    if (surface !== 'banner' || shown?.id !== requestedBanner) {
                        banner.hidden = true;
                        widget.configure({ promotions: { enabled: false } });
                    }
                });
            }
            banner.hidden = false;
            widget.configure({ promotions: { enabled: true } });
        } catch (error) {
            banner.hidden = true;
            console.warn('Moonbase regional banner unavailable', error);
        }
    }

    function render() {
        const currency = choices.find(input => input.checked).value;
        for (const offer of offers) renderOffer(offer, currency);
        renderBanner(currency);
        if (schema) {
            try {
                const data = JSON.parse(schema.textContent);
                for (const offer of data.offers) {
                    const amount = variationFor(offer.sku)?.price?.[currency];
                    if (Number.isFinite(amount) && amount >= 0) {
                        offer.price = amount;
                        offer.priceCurrency = currency;
                    } else {
                        delete offer.price;
                        delete offer.priceCurrency;
                    }
                }
                schema.textContent = JSON.stringify(data);
            } catch (error) {
                console.warn('Could not update checkout metadata', error);
            }
        }
    }

    function variationFor(productId) {
        return products.find(item => item?.id === productId)?.defaultVariation;
    }

    function renderOffer({ actions, description, links, initial, productId }, currency) {
        const variation = variationFor(productId);
        // Referral consent can update either link at any point. Keep its URL intact.
        for (const item of links) item.link.hidden = item.currency !== currency;
        const { link: buy, label } = links.find(item => !item.link.hidden);

        const amount = variation?.price?.[currency];
        if (!Number.isFinite(amount) || amount < 0) {
            buy.textContent = label;
            description.textContent = loading ? initial : description.dataset.unavailable;
            return;
        }

        const format = new Intl.NumberFormat(currency === 'USD' ? 'en-US' : 'en-IE', {
            style: 'currency', currency, trailingZeroDisplay: 'stripIfInteger',
        });
        const price = format.format(amount);
        const standard = variation.originalPrice?.[currency];
        const launch = variation.hasDiscount && Number.isFinite(standard) && standard > amount
            && variation.discount?.type === 'FlatAmountOffDiscount'
            && Object.hasOwn(launchNames, productId) && variation.discount.name === launchNames[productId];
        const copy = launch ? description.dataset.launch.replace('{standard}', format.format(standard))
                            : description.dataset.price;
        description.textContent = copy.replace('{price}', price);
        buy.textContent = actions.dataset.buy.replace('{price}', price);
    }

    group.addEventListener('click', () => { chosen = true; });
    group.addEventListener('change', () => {
        chosen = true;
        render();
    });
    group.hidden = false;

    // Ignore a stale response if the browser restores a cached page mid-request.
    let requestId = 0;
    async function loadPrices() {
        const request = ++requestId;
        products = [];
        promotion = undefined;
        loading = true;
        render();
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 8000);
        try {
            const response = await fetch(new URL('/api/customer/storefront', offers[0].checkout), {
                credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', signal: controller.signal,
            });
            if (!response.ok) throw new Error('Storefront HTTP ' + response.status);
            const store = await response.json();
            if (request !== requestId) return;
            if (!Array.isArray(store.products)) throw new Error('Missing storefront products');
            products = store.products;
            promotion = regionalPromotion(store);
            const suggested = choices.find(input => input.value === store.suggestedCurrency);
            if (suggested && !chosen && !group.matches(':focus-within')) suggested.checked = true;
        } catch (error) {
            console.warn('Moonbase prices unavailable', error);
        } finally {
            clearTimeout(timer);
            if (request === requestId) {
                loading = false;
                render();
            }
        }
    }

    loadPrices();
    window.addEventListener('pageshow', event => {
        if (event.persisted) loadPrices();
        render();
    });
})();
