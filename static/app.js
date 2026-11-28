const tg = window.Telegram?.WebApp;

if (tg) {
  tg.ready();
  tg.expand();
  if (tg.setHeaderColor) tg.setHeaderColor('#070b14');
  if (tg.setBackgroundColor) tg.setBackgroundColor('#070b14');
}

const ASSETS_DATA = {
  crypto: [
    { name: 'BTC/USD', payout: 88, tag: '🔥 24/7 Live', hot: true },
    { name: 'ETH/USD', payout: 87, tag: '🔥 24/7 Live', hot: true },
    { name: 'SOL/USD', payout: 86, tag: '⚡ Імпульс', hot: true },
    { name: 'XRP/USD', payout: 85, tag: '⚡ 24/7 Live', hot: true },
    { name: 'ADA/USD', payout: 84, tag: 'Стандарт', hot: false },
    { name: 'DOGE/USD', payout: 83, tag: 'Волатильний', hot: false },
  ],
  forex: [
    { name: 'EUR/USD', payout: 86, tag: 'Міжбанк', hot: false },
    { name: 'GBP/USD', payout: 85, tag: 'Міжбанк', hot: false },
    { name: 'USD/JPY', payout: 84, tag: 'Міжбанк', hot: false },
    { name: 'GBP/JPY', payout: 85, tag: 'Міжбанк', hot: false },
    { name: 'USD/CHF', payout: 83, tag: 'Міжбанк', hot: false },
    { name: 'AUD/CAD', payout: 82, tag: 'Міжбанк', hot: false },
    { name: 'EUR/JPY', payout: 83, tag: 'Міжбанк', hot: false },
    { name: 'XAU/USD (GOLD)', payout: 87, tag: 'Золото', hot: false },
  ]
};

let currentMarket = 'crypto';
let selectedAsset = ASSETS_DATA.crypto.at(0);
let selectedTimeframe = '2 хв';
let botLink = 'https://t.me';
let countdownInterval = null;

const topOtcList = document.getElementById('topOtcList');
const tabOtc = document.getElementById('tabOtc');
const tabForex = document.getElementById('tabForex');
const assetSelect = document.getElementById('assetSelect');
const livePriceBadge = document.getElementById('livePriceBadge');
const liveFeedLabel = document.getElementById('liveFeedLabel');
const tfButtons = document.querySelectorAll('.tf-btn');
const analyzeBtn = document.getElementById('analyzeBtn');
const analyzeBtnText = document.getElementById('analyzeBtnText');
const signalCard = document.getElementById('signalCard');
const marketClosedBox = document.getElementById('marketClosedBox');
const marketClosedText = document.getElementById('marketClosedText');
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
  const hotAssets = ASSETS_DATA.crypto.filter(item => item.hot);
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
        <span>Виплата:</span>
        <span class="otc-payout-val">~${item.payout}%</span>
      </div>
    `;

    card.addEventListener('click', () => {
      triggerHaptic('light');
      if (currentMarket !== 'crypto') {
        switchMarket('crypto');
      }
      selectedAsset = item;
      assetSelect.value = item.name;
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
    opt.textContent = `${item.name} (${item.tag})`;
    assetSelect.appendChild(opt);
  });
  selectedAsset = list.at(0);
}

function switchMarket(type) {
  currentMarket = type;
  if (type === 'crypto') {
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
  livePriceBadge.textContent = `Ціна: ${data.live_price}`;
  liveFeedLabel.textContent = data.source;

  const volatility = data.volatility;
  const volBar = document.getElementById('volatilityBar');
  const volStatus = document.getElementById('volatilityStatus');

  volBar.style.width = `${volatility}%`;

  if (volatility < 30) {
    volStatus.textContent = `Флет / Низька (${volatility}%)`;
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

function startEntryTimer(seconds, reason, isSkip) {
  if (countdownInterval) clearInterval(countdownInterval);
  const badge = document.getElementById('entryTimerBadge');
  const reasonEl = document.getElementById('entryReasonText');
  reasonEl.textContent = reason || '';

  if (isSkip) {
    badge.textContent = 'ПРОПУСТИТИ УГОДУ ⛔';
    badge.style.color = '#fbbf24';
    return;
  }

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
    analyzeBtnText.textContent = 'Аналіз живих свічок...';
    signalCard.classList.add('hidden');
  }
  marketClosedBox.classList.add('hidden');

  try {
    const params = new URLSearchParams({
      asset: selectedAsset.name,
      tf: selectedTimeframe,
    });
    const res = await fetch(`/api/analyze?${params.toString()}`);
    const payload = await res.json();

    if (!payload.ok || !payload.data) {
      livePriceBadge.textContent = 'Ринок закритий';
      marketClosedText.textContent = payload.error || 'Немає живих котирувань. Оберіть вкладку «Крипто 24/7».';
      marketClosedBox.classList.remove('hidden');
      if (showSignal) triggerHaptic('error');
      return;
    }

    const data = payload.data;
    applyMetricsToUI(data);

    if (showSignal) {
      const action = data.action;
      const probability = data.probability;

      document.getElementById('sigAsset').textContent = `${selectedAsset.name} (${data.live_price})`;
      document.getElementById('sigTime').textContent = selectedTimeframe;

      const dirEl = document.getElementById('sigDirection');
      const probCircle = document.getElementById('probCircle');
      const probText = document.getElementById('probText');
      const sigQuality = document.getElementById('sigQuality');

      if (action === 'SKIP') {
        dirEl.textContent = 'НЕ ВХОДИТИ (ОЧІКУВАННЯ) ⚠️';
        dirEl.className = 'sig-dir amber';
        signalCard.style.borderColor = 'rgba(251, 191, 36, 0.6)';
        probCircle.setAttribute('class', 'ring-val amber');
        sigQuality.className = 'amber';
        sigQuality.textContent = `Слабкий сигнал (${data.confirmations}/5)`;
        startEntryTimer(0, data.entry_reason, true);
      } else if (action === 'CALL') {
        dirEl.textContent = 'КУПИТИ / ВГОРУ 🟢';
        dirEl.className = 'sig-dir green';
        signalCard.style.borderColor = 'rgba(0, 230, 118, 0.5)';
        probCircle.setAttribute('class', 'ring-val green');
        sigQuality.className = 'green';
        sigQuality.textContent = `${data.confirmations}/5 індикаторів за ВГОРУ`;
        startEntryTimer(data.entry_delay_sec, data.entry_reason, false);
      } else {
        dirEl.textContent = 'ПРОДАТИ / ВНИЗ 🔴';
        dirEl.className = 'sig-dir red';
        signalCard.style.borderColor = 'rgba(255, 61, 87, 0.5)';
        probCircle.setAttribute('class', 'ring-val red');
        sigQuality.className = 'red';
        sigQuality.textContent = `${data.confirmations}/5 індикаторів за ВНИЗ`;
        startEntryTimer(data.entry_delay_sec, data.entry_reason, false);
      }

      probText.textContent = `${probability}%`;
      probCircle.setAttribute('stroke-dasharray', `${probability}, 100`);

      signalCard.classList.remove('hidden');
      triggerHaptic('success');
    }
  } catch (err) {
    marketClosedText.textContent = 'Помилка зв’язку з сервером. Спробуйте ще раз.';
    marketClosedBox.classList.remove('hidden');
    if (showSignal) triggerHaptic('error');
  } finally {
    if (showSignal) {
      analyzeBtn.disabled = false;
      analyzeBtnText.textContent = 'Аналізувати реальний ринок';
    }
  }
}

tabOtc.addEventListener('click', () => {
  triggerHaptic('light');
  switchMarket('crypto');
});

tabForex.addEventListener('click', () => {
  triggerHaptic('light');
  switchMarket('forex');
});

assetSelect.addEventListener('change', (e) => {
  triggerHaptic('light');
  const list = ASSETS_DATA[currentMarket];
  selectedAsset = list.find(i => i.name === e.target.value) || list.at(0);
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
    '📊 Реальний аналізатор ринку (RSI, EMA, MACD, Bollinger) для Comfort Trade!'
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
