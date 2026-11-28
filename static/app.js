const tg = window.Telegram?.WebApp;

if (tg) {
  tg.ready();
  tg.expand();
  if (tg.setHeaderColor) tg.setHeaderColor('#070b14');
  if (tg.setBackgroundColor) tg.setBackgroundColor('#070b14');
}

const ASSETS_DATA = {
  otc: [
    { name: 'EUR/USD OTC', payout: 92, tag: '💎 Топ профіт', hot: true },
    { name: 'GBP/JPY OTC', payout: 91, tag: '🔥 Популярний', hot: true },
    { name: 'USD/CHF OTC', payout: 89, tag: '💎 Топ профіт', hot: true },
    { name: 'GOLD OTC', payout: 90, tag: '🔥 Популярний', hot: true },
    { name: 'AUD/CAD OTC', payout: 88, tag: '⚡ Стабільний', hot: true },
    { name: 'BTC/USD OTC', payout: 87, tag: '🚀 Крипто', hot: false },
    { name: 'EUR/JPY OTC', payout: 86, tag: 'Стандарт', hot: false },
    { name: 'USD/CAD OTC', payout: 85, tag: 'Стандарт', hot: false },
  ],
  forex: [
    { name: 'EUR/USD', payout: 84, tag: 'Біржа', hot: false },
    { name: 'GBP/USD', payout: 83, tag: 'Біржа', hot: false },
    { name: 'USD/JPY', payout: 82, tag: 'Біржа', hot: false },
    { name: 'AUD/USD', payout: 80, tag: 'Біржа', hot: false },
    { name: 'EUR/GBP', payout: 79, tag: 'Біржа', hot: false },
  ]
};

let currentMarket = 'otc';
let selectedAsset = ASSETS_DATA.otc.at(0);
let selectedTimeframe = '5 сек';
let botLink = 'https://t.me';
let countdownInterval = null;

const topOtcList = document.getElementById('topOtcList');
const tabOtc = document.getElementById('tabOtc');
const tabForex = document.getElementById('tabForex');
const assetSelect = document.getElementById('assetSelect');
const assetPayoutBadge = document.getElementById('assetPayoutBadge');
const tfButtons = document.querySelectorAll('.tf-btn');
const analyzeBtn = document.getElementById('analyzeBtn');
const analyzeBtnText = document.getElementById('analyzeBtnText');
const signalCard = document.getElementById('signalCard');
const shareBtn = document.getElementById('shareBtn');

fetch('/api/config')
  .then(res => res.json())
  .then(data => {
    if (data.bot_link) botLink = data.bot_link;
  })
  .catch(() => {});

function triggerHaptic(type = 'light') {
  if (!tg?.HapticFeedback) return;
  if (type === 'success') {
    tg.HapticFeedback.notificationOccurred('success');
  } else if (type === 'error') {
    tg.HapticFeedback.notificationOccurred('error');
  } else {
    tg.HapticFeedback.impactOccurred(type);
  }
}
function renderTopOtc() {
  const hotAssets = ASSETS_DATA.otc.filter(item => item.hot);
  topOtcList.innerHTML = '';

  hotAssets.forEach(item => {
    const isSelected = selectedAsset && selectedAsset.name === item.name;
    const card = document.createElement('button');
    card.type = 'button';
    card.className = `otc-card ${isSelected ? 'selected' : ''}`;

    card.innerHTML = `
      <span class="otc-tag">${item.tag}</span>
      <div class="otc-name">${item.name}</div>
      <div class="otc-payout-row">
        <span>Профіт:</span>
        <span class="otc-payout-val">${item.payout}%</span>
      </div>
    `;

    card.addEventListener('click', () => {
      triggerHaptic('light');
      if (currentMarket !== 'otc') {
        switchMarket('otc');
      }
      selectedAsset = item;
      assetSelect.value = item.name;
      updateAssetUI();
      renderTopOtc();
      fetchRealAnalysis(false);
    });

    topOtcList.appendChild(card);
  });
}

function populateAssetSelect() {
  const list = ASSETS_DATA[currentMarket];
  assetSelect.innerHTML = '';
  list.forEach(item => {
    const opt = document.createElement('option');
    opt.value = item.name;
    opt.textContent = `${item.name} (${item.payout}%)`;
    assetSelect.appendChild(opt);
  });
  selectedAsset = list.at(0);
  updateAssetUI();
}

function updateAssetUI() {
  if (!selectedAsset) return;
  assetPayoutBadge.textContent = `Виплата: ${selectedAsset.payout}%`;
}

function switchMarket(type) {
  currentMarket = type;
  if (type === 'otc') {
    tabOtc.classList.add('active');
    tabForex.classList.remove('active');
  } else {
    tabForex.classList.add('active');
    tabOtc.classList.remove('active');
  }
  populateAssetSelect();
  renderTopOtc();
  fetchRealAnalysis(false);
}

function applyMetricsToUI(data) {
  const volatility = data.volatility;
  const volBar = document.getElementById('volatilityBar');
  const volStatus = document.getElementById('volatilityStatus');

  volBar.style.width = `${volatility}%`;

  if (volatility < 45) {
    volStatus.textContent = `Спокійний ринок (${volatility}%)`;
    volStatus.className = 'vol-status calm';
  } else if (volatility <= 74) {
    volStatus.textContent = `Оптимальна (${volatility}%)`;
    volStatus.className = 'vol-status optimal';
  } else {
    volStatus.textContent = `Висока турбулентність (${volatility}%)`;
    volStatus.className = 'vol-status high';
  }

  document.getElementById('rsiValue').textContent = Number(data.rsi).toFixed(1);

  const isBullTrend = data.ema_trend === 'Висхідний';
  const emaEl = document.getElementById('emaValue');
  emaEl.textContent = data.ema_trend;
  emaEl.className = `metric-val ${isBullTrend ? 'green' : 'red'}`;

  document.getElementById('trendPowerValue').textContent = data.trend_power;

  document.getElementById('bullPower').textContent = `${data.bull_pressure}%`;
  document.getElementById('bearPower').textContent = `${data.bear_pressure}%`;
  document.getElementById('bullBar').style.width = `${data.bull_pressure}%`;
}

function startEntryTimer(seconds, reason) {
  if (countdownInterval) clearInterval(countdownInterval);
  const badge = document.getElementById('entryTimerBadge');
  const reasonEl = document.getElementById('entryReasonText');
  reasonEl.textContent = reason || 'Точка входу розрахована';

  if (!seconds || seconds <= 0) {
    badge.textContent = 'ЗАРАЗ (0–5 сек) ⚡';
    badge.style.color = '#00e676';
    return;
  }

  let left = seconds;
  badge.textContent = `Через ${left} сек`;
  badge.style.color = '#38bdf8';

  countdownInterval = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      clearInterval(countdownInterval);
      badge.textContent = 'ЗАХОДИМО ЗАРАЗ! 🚀';
      badge.style.color = '#00e676';
      triggerHaptic('success');
    } else {
      badge.textContent = `Через ${left} сек`;
    }
  }, 1000);
}
async function fetchRealAnalysis(showSignal = false) {
  if (showSignal) {
    triggerHaptic('medium');
    analyzeBtn.disabled = true;
    analyzeBtnText.textContent = 'Розрахунок свічок та входу...';
    signalCard.classList.add('hidden');
  }

  try {
    const params = new URLSearchParams({
      asset: selectedAsset.name,
      tf: selectedTimeframe,
    });
    const res = await fetch(`/api/analyze?${params.toString()}`);
    const payload = await res.json();

    if (!payload.ok || !payload.data) {
      throw new Error(payload.error || 'Помилка аналізу');
    }

    const data = payload.data;
    applyMetricsToUI(data);

    if (showSignal) {
      const isCall = data.direction === 'CALL';
      const probability = data.probability;

      document.getElementById('sigAsset').textContent = selectedAsset.name;
      document.getElementById('sigTime').textContent = selectedTimeframe;

      const dirEl = document.getElementById('sigDirection');
      const probCircle = document.getElementById('probCircle');
      const probText = document.getElementById('probText');
      const sigQuality = document.getElementById('sigQuality');

      if (isCall) {
        dirEl.textContent = 'КУПИТИ / ВГОРУ 🟢';
        dirEl.className = 'sig-dir green';
        signalCard.style.borderColor = 'rgba(0, 230, 118, 0.5)';
        probCircle.setAttribute('class', 'ring-val green');
        sigQuality.className = 'green';
      } else {
        dirEl.textContent = 'ПРОДАТИ / ВНИЗ 🔴';
        dirEl.className = 'sig-dir red';
        signalCard.style.borderColor = 'rgba(255, 61, 87, 0.5)';
        probCircle.setAttribute('class', 'ring-val red');
        sigQuality.className = 'red';
      }

      probText.textContent = `${probability}%`;
      probCircle.setAttribute('stroke-dasharray', `${probability}, 100`);

      if (data.confirmations >= 4) {
        sigQuality.textContent = 'Максимальна (Збіг 4/4)';
      } else if (data.confirmations === 3) {
        sigQuality.textContent = 'Висока (Збіг 3/4)';
      } else {
        sigQuality.textContent = `Помірна (Збіг ${data.confirmations}/4)`;
      }

      startEntryTimer(data.entry_delay_sec, data.entry_reason);

      signalCard.classList.remove('hidden');
      triggerHaptic('success');
    }
  } catch (err) {
    if (showSignal) {
      triggerHaptic('error');
      if (tg?.showAlert) {
        tg.showAlert(err.message || 'Не вдалося отримати котирування. Спробуй ще раз.');
      }
    }
  } finally {
    if (showSignal) {
      analyzeBtn.disabled = false;
      analyzeBtnText.textContent = 'Аналізувати ринок Comfort Trade';
    }
  }
}

tabOtc.addEventListener('click', () => {
  triggerHaptic('light');
  switchMarket('otc');
});

tabForex.addEventListener('click', () => {
  triggerHaptic('light');
  switchMarket('forex');
});

assetSelect.addEventListener('change', (e) => {
  triggerHaptic('light');
  const list = ASSETS_DATA[currentMarket];
  selectedAsset = list.find(i => i.name === e.target.value) || list.at(0);
  updateAssetUI();
  renderTopOtc();
  fetchRealAnalysis(false);
});

tfButtons.forEach(btn => {
  btn.addEventListener('click', () => {
    triggerHaptic('light');
    tfButtons.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    selectedTimeframe = btn.dataset.tf;
    fetchRealAnalysis(false);
  });
});

analyzeBtn.addEventListener('click', () => {
  fetchRealAnalysis(true);
});

shareBtn.addEventListener('click', () => {
  triggerHaptic('light');
  const shareText = encodeURIComponent(
    '📊 Крутий аналізатор ринку та OTC-сигналів для Comfort Trade! Перевіряй волатильність та % вірогідності:'
  );
  const shareUrl = `https://t.me{encodeURIComponent(botLink)}&text=${shareText}`;

  if (tg && tg.openTelegramLink) {
    tg.openTelegramLink(shareUrl);
  } else {
    window.open(shareUrl, '_blank');
  }
});

populateAssetSelect();
renderTopOtc();
fetchRealAnalysis(false);
