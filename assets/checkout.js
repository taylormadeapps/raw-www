'use strict';

// RAW owns this file. The MPC and TayPE sites serve identical local copies.
(() => {
    if (typeof siteIsNavigating !== 'undefined' && siteIsNavigating) return;

    const actions = document.querySelector('.checkout-actions');
    const description = document.querySelector('[data-checkout-price]');
    const group = actions.querySelector('.checkout-currencies');
    const links = Array.from(actions.querySelectorAll('a'), link => ({
        link, currency: new URL(link.href).searchParams.get('currency'), label: link.textContent,
    }));
    const checkout = new URL(links[0].link.href);
    const productId = checkout.pathname.split('/').pop();
    const choices = Array.from(group.querySelectorAll('input'));
    const initial = description.textContent;
    let chosen = false;
    let variation;
    let loading = true;

    function render() {
        const currency = choices.find(input => input.checked).value;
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
        const launch = variation.hasDiscount && Number.isFinite(standard) && standard > amount;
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

    async function loadPrices() {
        variation = undefined;
        loading = true;
        render();
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 8000);
        try {
            const response = await fetch(new URL('/api/customer/storefront', checkout), {
                credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', signal: controller.signal,
            });
            if (!response.ok) throw new Error('Storefront HTTP ' + response.status);
            const store = await response.json();
            const product = store.products.find(item => item.id === productId);
            if (!product?.defaultVariation?.price) throw new Error('Missing price for ' + productId);
            variation = product.defaultVariation;
            const suggested = choices.find(input => input.value === store.suggestedCurrency);
            if (suggested && !chosen && !group.matches(':focus-within')) suggested.checked = true;
        } catch (error) {
            console.warn('Moonbase prices unavailable', error);
        } finally {
            clearTimeout(timer);
            loading = false;
            render();
        }
    }

    loadPrices();
    window.addEventListener('pageshow', event => {
        if (event.persisted) loadPrices();
        render();
    });
})();
