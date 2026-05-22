const $ = (sel) => document.querySelector(sel);

const form = $("#search-form");
const topicInput = $("#topic");
const searchBtn = $("#search-btn");
const btnText = $(".search__btn-text");
const btnSpinner = $(".search__btn-spinner");
const main = $("#main");
const emptyState = $("#empty-state");
const errorState = $("#error-state");
const errorText = $("#error-text");
const errorRetry = $("#error-retry");
const digestTopic = $("#digest-topic");
const digestNotice = $("#digest-notice");
const digestText = $("#digest-text");
const articlesCount = $("#articles-count");
const articlesGrid = $("#articles-grid");
const statusEl = $("#status");
const chips = $("#chips");

let lastTopic = "";

async function checkHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    if (data.news_api && data.ai_api) {
      const provider = data.ai_provider ? data.ai_provider.charAt(0).toUpperCase() + data.ai_provider.slice(1) : "AI";
      statusEl.textContent = `${provider} + NewsAPI connected`;
      statusEl.className = "status status--ok";
    } else {
      const missing = [];
      if (!data.news_api) missing.push("NewsAPI");
      if (!data.ai_api) missing.push(data.ai_provider || "AI");
      statusEl.textContent = `Missing: ${missing.join(", ")}`;
      statusEl.className = "status status--warn";
    }
  } catch {
    statusEl.textContent = "Backend offline";
    statusEl.className = "status status--warn";
  }
}

function setLoading(loading) {
  searchBtn.disabled = loading;
  btnText.hidden = loading;
  btnSpinner.hidden = !loading;
}

function showError(message) {
  errorState.hidden = false;
  main.hidden = true;
  emptyState.hidden = true;
  errorText.textContent = message;
}

function hideError() {
  errorState.hidden = true;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

function renderCard(article) {
  const sentiment = article.sentiment || "neutral";
  const imageBlock = article.image
    ? `<div class="card__image-wrap">
         <img class="card__image" src="${escapeHtml(article.image)}" alt="" loading="lazy" onerror="this.parentElement.remove()" />
       </div>`
    : "";

  const link = article.url
    ? `<a class="card__link" href="${escapeHtml(article.url)}" target="_blank" rel="noopener noreferrer">
         Read article →
       </a>`
    : "";

  return `
    <article class="card">
      ${imageBlock}
      <div class="card__body">
        <div class="card__meta">
          <span class="card__source">${escapeHtml(article.source)}</span>
          <span class="sentiment sentiment--${sentiment}">${sentiment}</span>
        </div>
        <h3 class="card__title">${escapeHtml(article.title)}</h3>
        <p class="card__summary">${escapeHtml(article.summary)}</p>
        ${link}
      </div>
    </article>
  `;
}

function renderResults(data) {
  hideError();
  emptyState.hidden = true;
  main.hidden = false;

  digestTopic.textContent = data.topic;
  digestText.textContent = data.digest;
  digestNotice.hidden = !data.ai_fallback;
  document.getElementById("digest-section").classList.toggle("digest--fallback", !!data.ai_fallback);
  articlesCount.textContent = data.count;
  articlesGrid.innerHTML = data.articles.map(renderCard).join("");
}

async function fetchNews(topic) {
  lastTopic = topic;
  setLoading(true);
  hideError();

  try {
    const params = new URLSearchParams({ topic });
    const res = await fetch(`/api/news?${params}`);
    const data = await res.json();

    if (!res.ok) {
      let detail = data.detail;
      if (Array.isArray(detail)) {
        detail = detail.map((d) => d.msg || JSON.stringify(d)).join(", ");
      }
      throw new Error(detail || `Request failed (${res.status})`);
    }

    renderResults(data);
  } catch (err) {
    showError(err.message || "Something went wrong. Please try again.");
  } finally {
    setLoading(false);
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const topic = topicInput.value.trim();
  if (topic) fetchNews(topic);
});

chips.addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  const topic = chip.dataset.topic;
  topicInput.value = topic;
  fetchNews(topic);
});

errorRetry.addEventListener("click", () => {
  if (lastTopic) fetchNews(lastTopic);
  else hideError();
});

checkHealth();
