(function() {
    'use strict';

    function formatMoney(value) {
        return 'C$ ' + (parseFloat(value) || 0).toFixed(2);
    }

    document.addEventListener('DOMContentLoaded', function() {
        var form = document.querySelector('[data-payment-modal-form]');
        if (!form) return;

        var modalEl = document.getElementById('paymentModal');
        if (!modalEl || typeof bootstrap === 'undefined') return;

        var modal = new bootstrap.Modal(modalEl);
        var total = parseFloat(form.dataset.total) || 0;

        var hiddenPayment = form.querySelector('[name="payment_type"]');
        var hiddenCurrency = form.querySelector('[name="received_currency"]');
        var hiddenRate = form.querySelector('[name="exchange_rate"]');
        var hiddenAmount = form.querySelector('[name="amount_received"]');
        var openBtn = form.querySelector('[data-payment-modal-open]');

        var modalLabel = document.getElementById('paymentModalLabel');
        var typeStep = document.getElementById('payment-type-step');
        var amountStep = document.getElementById('payment-amount-step');
        var rateGroup = document.getElementById('payment-rate-group');
        var amountInput = document.getElementById('paymentAmountInput');
        var currencyLabel = document.getElementById('paymentAmountCurrency');
        var equivalentEl = document.getElementById('paymentAmountEquivalent');
        var changeEl = document.getElementById('paymentChangeAmount');
        var warningEl = document.getElementById('paymentAmountWarning');
        var backBtn = document.getElementById('paymentBackBtn');
        var confirmBtn = document.getElementById('paymentConfirmBtn');

        var currentCurrency = 'NIO';
        var amountTyped = false;
        /* En movil el campo es solo lectura para evitar el teclado nativo; en escritorio
           se permite escribir normalmente. */
        var touchMode = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
        var modalOpen = false;

        modalEl.addEventListener('show.bs.modal', function() {
            modalOpen = true;
        });
        modalEl.addEventListener('hidden.bs.modal', function() {
            modalOpen = false;
        });

        if (!touchMode && amountInput) {
            amountInput.removeAttribute('readonly');
            amountInput.removeAttribute('inputmode');
            amountInput.addEventListener('input', function() {
                this.value = sanitizeAmount(this.value.replace(/,/g, '.'));
                amountTyped = true;
                updateAmountView();
            });
        }

        function sanitizeAmount(value) {
            var text = value;
            var dotIndex = text.indexOf('.');
            var intPart = dotIndex === -1 ? text : text.slice(0, dotIndex);
            var decPart = dotIndex === -1 ? '' : text.slice(dotIndex + 1);

            intPart = intPart.replace(/[^0-9]/g, '');
            decPart = decPart.replace(/[^0-9]/g, '').slice(0, 2);
            intPart = intPart.slice(0, 7 - decPart.length).replace(/^0+(?=\d)/, '');

            if (dotIndex === -1) {
                return intPart;
            }
            return (intPart === '' ? '0' : intPart) + '.' + decPart;
        }

        function currentRate() {
            return parseFloat(modalEl.dataset.exchangeRate) || 0;
        }

        function isUsd() {
            return currentCurrency === 'USD';
        }

        function showTypeStep() {
            currentCurrency = 'NIO';
            amountTyped = false;
            if (modalLabel) modalLabel.textContent = 'Forma de Pago';
            if (typeStep) typeStep.style.display = '';
            if (amountStep) amountStep.style.display = 'none';
            if (backBtn) backBtn.style.display = 'none';
            if (confirmBtn) confirmBtn.style.display = 'none';
            if (amountInput) amountInput.value = '';
        }

        function updateAmountView() {
            var received = parseFloat(amountInput.value) || 0;
            var usd = isUsd();
            var rate = currentRate();
            var rateInvalid = usd && rate <= 0;
            var receivedCs = usd ? received * rate : received;

            if (equivalentEl) {
                if (usd && received > 0 && !rateInvalid) {
                    equivalentEl.style.display = '';
                    equivalentEl.textContent = 'Equivale a C$ ' + receivedCs.toFixed(2) +
                        ' (tipo de cambio C$ ' + rate.toFixed(4) + ' por US$)';
                } else {
                    equivalentEl.style.display = 'none';
                }
            }

            if (received === 0) {
                changeEl.textContent = 'Sin monto';
                changeEl.classList.add('text-body-secondary');
                changeEl.classList.remove('fw-semibold');
            } else if (rateInvalid) {
                changeEl.textContent = 'Tipo de cambio inválido';
                changeEl.classList.add('text-body-secondary');
                changeEl.classList.remove('fw-semibold');
            } else {
                changeEl.textContent = formatMoney(receivedCs - total);
                changeEl.classList.remove('text-body-secondary');
                changeEl.classList.add('fw-semibold');
            }

            var warningText = '';
            if (rateInvalid) {
                warningText = 'Ingrese un tipo de cambio válido (C$ por US$).';
            } else if (received <= 0) {
                warningText = 'Ingrese el monto recibido.';
            } else if (receivedCs < total) {
                if (usd) {
                    warningText = 'US$ ' + received.toFixed(2) + ' equivalen a C$ ' +
                        receivedCs.toFixed(2) + ', menor que el total (C$ ' +
                        total.toFixed(2) + '). Faltan C$ ' +
                        (total - receivedCs).toFixed(2) + '.';
                } else {
                    warningText = 'El monto recibido es menor que el total de la factura (C$ ' +
                        total.toFixed(2) + '). Faltan C$ ' +
                        (total - received).toFixed(2) + '.';
                }
            }
            if (warningEl) {
                warningEl.style.display = warningText ? '' : 'none';
                warningEl.textContent = warningText;
            }

            if (confirmBtn) {
                confirmBtn.disabled = received <= 0 || rateInvalid || receivedCs < total;
            }
        }

        function pressAmountKey(key) {
            var current = amountInput.value;

            if (key === 'clear') {
                amountInput.value = '';
                amountTyped = false;
            } else if (key === 'backspace') {
                amountInput.value = current.length > 1 ? current.slice(0, -1) : '';
                amountTyped = true;
            } else if (key === 'dot') {
                if (current.indexOf('.') === -1) {
                    amountInput.value = (current === '' ? '0' : current) + '.';
                    amountTyped = true;
                }
            } else {
                var next;
                if (!amountTyped) {
                    next = key;
                    amountTyped = true;
                } else if (current === '0') {
                    next = key;
                } else {
                    next = current === '' ? key : current + key;
                }

                // Maximo 7 digitos (incluye el punto decimal)
                if (next.replace('.', '').length > 7) {
                    return;
                }
                // No se permiten mas de 2 decimales
                var dotIndex = next.indexOf('.');
                if (dotIndex !== -1 && next.length - dotIndex > 3) {
                    return;
                }
                amountInput.value = next;
            }

            updateAmountView();
        }

        function showAmountStep(currency, label) {
            currentCurrency = currency;
            amountTyped = false;
            if (modalLabel) modalLabel.textContent = label;
            if (typeStep) typeStep.style.display = 'none';
            if (amountStep) amountStep.style.display = '';
            if (backBtn) backBtn.style.display = '';
            if (confirmBtn) {
                confirmBtn.style.display = '';
                confirmBtn.disabled = true;
            }
            if (rateGroup) rateGroup.style.display = currency === 'USD' ? '' : 'none';
            if (currencyLabel) currencyLabel.textContent = currency === 'USD' ? 'US$' : 'C$';
            amountInput.value = currency === 'USD' ? '' : total.toFixed(2);
            updateAmountView();
            if (!touchMode) {
                amountInput.focus();
                amountInput.select();
            }
        }

        function submitForm(payment, currency, rate, amount) {
            hiddenPayment.value = payment;
            hiddenCurrency.value = currency;
            hiddenRate.value = rate;
            hiddenAmount.value = amount;
            form.submit();
        }

        modalEl.querySelectorAll('.payment-method-btn').forEach(function(btn) {
            btn.addEventListener('click', function() {
                var payment = this.dataset.payment;
                if (payment === 'EFECTIVO') {
                    showAmountStep(this.dataset.currency || 'NIO', this.dataset.label || 'Efectivo');
                } else {
                    submitForm(payment, 'NIO', '', '');
                }
            });
        });

        modalEl.querySelectorAll('#payment-keypad .amount-key').forEach(function(key) {
            key.addEventListener('click', function() {
                pressAmountKey(this.dataset.key);
            });
        });

        if (backBtn) {
            backBtn.addEventListener('click', showTypeStep);
        }

        if (confirmBtn) {
            confirmBtn.addEventListener('click', function() {
                if (confirmBtn.disabled) return;
                submitForm(
                    'EFECTIVO',
                    currentCurrency,
                    isUsd() ? currentRate().toFixed(4) : '',
                    amountInput.value
                );
            });
        }

        if (openBtn) {
            openBtn.addEventListener('click', function() {
                showTypeStep();
                modal.show();
            });
        }

        document.addEventListener('keydown', function(event) {
            if (!modalOpen) return;
            if (amountStep.style.display === 'none') return;

            if (event.key === 'Enter') {
                event.preventDefault();
                if (confirmBtn && !confirmBtn.disabled) {
                    confirmBtn.click();
                }
            } else if (!touchMode && event.target === amountInput) {
                // En escritorio el campo editable maneja digitos, punto y Backspace de forma nativa
                return;
            } else if (event.key === 'Backspace') {
                event.preventDefault();
                pressAmountKey('backspace');
            } else if (event.key === '.' || event.key === ',') {
                pressAmountKey('dot');
            } else if (/^[0-9]$/.test(event.key)) {
                pressAmountKey(event.key);
            }
        });
    });
})();
