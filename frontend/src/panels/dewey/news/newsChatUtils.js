export const NEWS_CHAT_ACTIONS = Object.freeze({
  ASK: 'ask',
  SUMMARIZE: 'summarize',
  WHY_IT_MATTERS: 'why-it-matters',
  ARCADE_CONNECTION: 'arcade-connection'
})

export function getArticleId(article) {
  return String(article?.article_id || article?.id || '').trim()
}

export function buildVisibleArticleIds(articles = [], limit = 10) {
  const ids = []
  const seen = new Set()

  for (const article of articles || []) {
    const id = getArticleId(article)
    if (!id || seen.has(id)) continue
    ids.push(id)
    seen.add(id)
    if (ids.length >= limit) break
  }

  return ids
}

export function buildNewsActionMessage(action, article) {
  const title = String(article?.title || 'this story').trim()
  const source = String(article?.source || 'the current news source').trim()

  switch (action) {
    case NEWS_CHAT_ACTIONS.SUMMARIZE:
      return `Summarize "${title}" from ${source}.`
    case NEWS_CHAT_ACTIONS.WHY_IT_MATTERS:
      return `Why does "${title}" from ${source} matter?`
    case NEWS_CHAT_ACTIONS.ARCADE_CONNECTION:
      return `Connect "${title}" from ${source} back to arcade history or arcade culture.`
    case NEWS_CHAT_ACTIONS.ASK:
    default:
      return `Tell me more about "${title}" from ${source}.`
  }
}

export function normalizeCitedArticles(value) {
  if (!Array.isArray(value)) return []

  return value
    .map((article) => ({
      article_id: getArticleId(article),
      title: String(article?.title || '').trim(),
      source: String(article?.source || 'Unknown').trim(),
      published_relative: String(article?.published_relative || 'Unknown').trim(),
      url: String(article?.url || '').trim(),
      summary: String(article?.summary || '').trim()
    }))
    .filter((article) => article.article_id && article.title)
}
