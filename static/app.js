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
    { name: 'BTC/USD OTC', payout: 87, tag: '🚀 Волатильний', hot: false },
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
let selectedAsset = ASSETS_DATA.otc;
let selectedTimeframe = '1 хв';
let botLink = 'https://t.me';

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
  } else {
    tg.HapticFeedback.impactOccurred(type);
  }
}

function renderTopOtc() {
  const hotAssets = ASSETS_DATA.otc.filter(item => item.hot);
  topOtcList.innerHTML = '';

  hotAssets.forEach(item => {
    const isSelected = selectedAsset.name === item.name;
    const card = document.createElement('button');
    card.className = `flex-shrink-0 w-36 p-3 rounded-2xl text-left transition active:scale-95 border ${
      isSelected
        ? 'bg-emerald-500/15 border-emerald-400 shadow-lg shadow-emerald-500/10'
        : 'glass-card border-white/10 hover:border-white/20'
    }`;

    card.innerHTML = `
      <div class="flex items-center justify-between mb-1.5">
        <span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-400/15 text-amber-300 border border-amber-400/20">
          ${item.tag}
        </span>
      </div>
      <div class="text-xs font-extrabold text-white truncate">${item.name}</div>
      <div class="mt-1 flex items-baseline justify-between">
        <span class="text-[10px] text-slate-400">Профіт:</span>
        <span class="text-sm font-black text-emerald-400">${item.payout}%</span>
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
      simulateLiveMarketMetrics();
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
  selectedAsset = list;
  updateAssetUI();
}

function updateAssetUI() {
  assetPayoutBadge.textContent = `Виплата: ${selectedAsset.payout}%`;
}

function switchMarket(type) {
  currentMarket = type;
  if (type === 'otc') {
    tabOtc.classList.add('active');
    tabOtc.classList.remove('text-slate-400');
    tabForex.classList.remove('active');
    tabForex.classList.add('text-slate-400');
  } else {
    tabForex.classList.add('active');
    tabForex.classList.remove('text-slate-400');
    tabOtc.classList.remove('active');
    tabOtc.classList.add('text-slate-400');
  }
  populateAssetSelect();
  renderTopOtc();
  simulateLiveMarketMetrics();
}

function simulateLiveMarketMetrics() {
  const volatility = Math.floor(Math.random() * (88 - 35 + 1)) + 35;
  const volBar = document.getElementById('volatilityBar');
  const volStatus = document.getElementById('volatilityStatus');

  volBar.style.width = `${volatility}%`;

  if (volatility < 45) {
    volStatus.textContent = `Спокійний ринок (${volatility}%)`;
    volStatus.className = 'text-xs font-bold text-cyan-400';
  } else if (volatility <= 74) {
    volStatus.textContent = `Оптимальна (${volatility}%)`;
    volStatus.className = 'text-xs font-bold text-emerald-400';
  } else {
    volStatus.textContent = `Висока турбулентність (${volatility}%)`;
    volStatus.className = 'text-xs font-bold text-rose-400';
  }

  const rsi = (Math.random() * (76 - 24) + 24).toFixed(1);
  document.getElementById('rsiValue').textContent = rsi;

  const isBull = parseFloat(rsi) >= 50;
  const emaEl = document.getElementById('emaValue');
  emaEl.textContent = isBull ? 'Висхідний' : 'Низхідний';
  emaEl.className = `text-sm font-extrabold mt-0.5 ${isBull ? 'text-emerald-400' : 'text-rose-400'}`;

  const powers = ['Середня', 'Висока', 'Максимальна'];
  document.getElementById('trendPowerValue').textContent =
    powers[Math.floor(Math.random() * powers.length)];

  const bullPercent = isBull
    ? Math.floor(Math.random() * (78 - 56 + 1)) + 56
    : Math.floor(Math.random() * (44 - 25 + 1)) + 25;
  const bearPercent = 100 - bullPercent;

  document.getElementById('bullPower').textContent = `${bullPercent}%`;
  document.getElementById('bearPower').textContent = `${bearPercent}%`;
  document.getElementById('bullBar').style.width = `${bullPercent}%`;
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
  selectedAsset = list.find(i => i.name === e.target.value) || list;
  updateAssetUI();
  renderTopOtc();
  simulateLiveMarketMetrics();
});

tfButtons.forEach(btn => {
  btn.addEventListener('click', () => {
    triggerHaptic('light');
    tfButtons.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    selectedTimeframe = btn.dataset.tf;
  });
});

analyzeBtn.addEventListener('click', () => {
  triggerHaptic('medium');
  analyzeBtn.disabled = true;
  analyzeBtnText.textContent = 'Сканування Comfort Trade...';
  signalCard.classList.add('hidden');

  setTimeout(() => {
    simulateLiveMarketMetrics();

    const bullPercent = parseInt(document.getElementById('bullPower').textContent, 10);
    const isCall = bullPercent >= 50;

    const baseConfidence = isCall ? bullPercent : 100 - bullPercent;
    const probability = Math.min(94, Math.max(76, baseConfidence + Math.floor(Math.random() * 16)));

    document.getElementById('sigAsset').textContent = selectedAsset.name;
    document.getElementById('sigTime').textContent = selectedTimeframe;

    const dirEl = document.getElementById('sigDirection');
    const probCircle = document.getElementById('probCircle');
    const probText = document.getElementById('probText');
    const sigQuality = document.getElementById('sigQuality');

    if (isCall) {
      dirEl.textContent = 'КУПИТИ / ВГОРУ 🟢';
      dirEl.className = 'text-xl font-black tracking-wide pt-1 text-[#00E676]';
      signalCard.style.borderColor = 'rgba(0, 230, 118, 0.45)';
      probCircle.setAttribute('class', 'text-[#00E676] transition-all duration-1000 ease-out');
    } else {
      dirEl.textContent = 'ПРОДАТИ / ВНИЗ 🔴';
      dirEl.className = 'text-xl font-black tracking-wide pt-1 text-[#FF3D57]';
      signalCard.style.borderColor = 'rgba(255, 61, 87, 0.45)';
      probCircle.setAttribute('class', 'text-[#FF3D57] transition-all duration-1000 ease-out');
    }

    probText.textContent = `${probability}%`;
    probCircle.setAttribute('stroke-dasharray', `${probability}, 100`);

    sigQuality.textContent = probability >= 85
      ? 'Максимальна (Збіг 4/4)'
      : 'Висока (Збіг 3/4)';

    signalCard.classList.remove('hidden');
    analyzeBtn.disabled = false;
    analyzeBtnText.textContent = 'Аналізувати ринок Comfort Trade';
    triggerHaptic('success');
  }, 1500);
});

shareBtn.addEventListener('click', () => {
  triggerHaptic('light');
  const shareText = encodeURIComponent(
    '📊 Крутий аналізатор ринку та OTC-сигналів для Comfort Trade! Перевіряй волатильність та % вірогідності:'
  );
  const shareUrl = `https://t.meshare/url?url=${encodeURIComponent(botLink)}&text=${shareText}`;

  if (tg && tg.openTelegramLink) {
    tg.openTelegramLink(shareUrl);
  } else {
    window.open(shareUrl, '_blank');
  }
});

populateAssetSelect();
renderTopOtc();
simulateLiveMarketMetrics();
