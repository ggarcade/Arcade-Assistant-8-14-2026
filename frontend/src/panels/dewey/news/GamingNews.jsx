import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import PropTypes from 'prop-types'
import NewsChatSidebar from './NewsChatSidebar'
import {
  NEWS_CHAT_ACTIONS,
  buildNewsActionMessage
} from './newsChatUtils'
import {
  getCacheStats,
  getHeadlines,
  getSources,
  getTrending,
  refreshHeadlines
} from '../../../services/newsClient'
import './GamingNews.css'

function formatCacheLabel(cacheInfo) {
  if (!cacheInfo) return 'News cache not loaded'
  if (cacheInfo.cacheAgeMinutes == null) return 'Updated just now'
  return `${cacheInfo.totalAvailable || 0} articles - updated ${cacheInfo.cacheAgeMinutes} min ago`
}

export default function GamingNews({ onExit }) {
  const [headlines, setHeadlines] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState(null)
  const [sources, setSources] = useState([])
  const [selectedSource, setSelectedSource] = useState('all')
  const [searchTerm, setSearchTerm] = useState('')
  const [view, setView] = useState('headlines')
  const [trending, setTrending] = useState(null)
  const [cacheInfo, setCacheInfo] = useState(null)
  const [sourceStats, setSourceStats] = useState({})
  const isInitialLoadRef = useRef(true)
  const [chatOpen, setChatOpen] = useState(false)
  const [selectedArticle, setSelectedArticle] = useState(null)
  const [queuedPrompt, setQueuedPrompt] = useState('')

  const unavailableSources = useMemo(() => {
    return Object.entries(sourceStats)
      .filter(([, status]) => status?.status === 'error' || status?.status === 'empty')
      .map(([key, status]) => ({
        key,
        name: status.name || key,
        status: status.status
      }))
  }, [sourceStats])

  const loadStats = useCallback(async () => {
    try {
      const data = await getCacheStats()
      setSourceStats(data.source_breakdown || data.source_health || {})
    } catch (err) {
      console.warn('Failed to load news stats:', err)
    }
  }, [])

  const loadSources = useCallback(async () => {
    try {
      const data = await getSources()
      setSources(data.sources || [])
    } catch (err) {
      console.warn('Failed to load news sources:', err)
    }
  }, [])

  const loadHeadlines = useCallback(async (retryCount = 0) => {
    setLoading(true)
    setError(null)

    try {
      const options = {
        limit: 100,
        ...(selectedSource !== 'all' && { source: selectedSource }),
        ...(searchTerm && { search: searchTerm })
      }
      const data = await getHeadlines(options)

      setHeadlines(data.headlines || [])
      setCacheInfo({
        cached: data.cached,
        cacheAgeMinutes: data.cache_age_minutes,
        totalAvailable: data.total_available,
        fetchedAt: data.fetched_at,
        cacheTimestamp: data.cache_timestamp
      })
      if (data.source_health) {
        setSourceStats(data.source_health)
      }
      isInitialLoadRef.current = false
      setError(null)
    } catch (err) {
      if (isInitialLoadRef.current && retryCount < 2) {
        setTimeout(() => loadHeadlines(retryCount + 1), 2000)
        return
      }
      setError(err.message || 'Failed to load gaming news')
    } finally {
      setLoading(false)
    }
  }, [searchTerm, selectedSource])

  const loadTrending = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const data = await getTrending(24, 10)
      setTrending(data)
      if (data.source_health) {
        setSourceStats(data.source_health)
      }
    } catch (err) {
      setError(err.message || 'Failed to load trending topics')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadHeadlines()
  }, [loadHeadlines])

  useEffect(() => {
    loadSources()
    loadStats()
  }, [loadSources, loadStats])

  const handleViewChange = (newView) => {
    setView(newView)
    if (newView === 'trending' && !trending) {
      loadTrending()
    }
  }

  const openArticle = (url) => {
    if (url) {
      window.open(url, '_blank', 'noopener,noreferrer')
    }
  }

  const openNewsChat = (article = null, prompt = '') => {
    setSelectedArticle(article)
    setQueuedPrompt(prompt)
    setChatOpen(true)
  }

  const handleArticleAction = (event, action, article) => {
    event.stopPropagation()
    openNewsChat(article, buildNewsActionMessage(action, article))
  }

  const handleRefresh = async () => {
    setRefreshing(true)
    setError(null)
    try {
      await refreshHeadlines()
      await loadHeadlines()
      await loadStats()
      if (view === 'trending') {
        await loadTrending()
      }
    } catch (err) {
      setError(err.message || 'Failed to refresh headlines')
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <div className="gaming-news-wrapper">
      <div className="news-header">
        <div className="header-left">
          <div className="news-icon">
            <img src="/dewey-news.png" alt="Gaming News" />
          </div>
          <div className="header-info">
            <h1>Gaming News</h1>
            <div className="news-subtitle">{formatCacheLabel(cacheInfo)}</div>
          </div>
        </div>
        <div className="header-actions">
          <button className="refresh-news-btn" onClick={handleRefresh} disabled={refreshing}>
            {refreshing ? 'Refreshing...' : 'Refresh'}
          </button>
          <button className="chat-btn" onClick={() => openNewsChat(null, '')}>
            Chat with Dewey
          </button>
          <button className="exit-btn" onClick={onExit}>
            Back to Dewey
          </button>
        </div>
      </div>

      <div className="news-status-row">
        <span className={`cache-pill ${cacheInfo?.cached ? 'fresh' : 'stale'}`}>
          {cacheInfo?.cached ? 'RSS cache fresh' : 'RSS cache warming'}
        </span>
        {unavailableSources.length > 0 ? (
          <span className="source-warning">
            {unavailableSources.length} source{unavailableSources.length === 1 ? '' : 's'} limited
          </span>
        ) : (
          <span className="source-ok">Sources responding</span>
        )}
      </div>

      <div className="view-tabs">
        <button
          className={`tab-btn ${view === 'headlines' ? 'active' : ''}`}
          onClick={() => handleViewChange('headlines')}
        >
          Headlines
        </button>
        <button
          className={`tab-btn ${view === 'trending' ? 'active' : ''}`}
          onClick={() => handleViewChange('trending')}
        >
          Trending
        </button>
      </div>

      {view === 'headlines' && (
        <div className="news-filters">
          <div className="filter-group">
            <label htmlFor="dewey-news-source">Source:</label>
            <select
              id="dewey-news-source"
              value={selectedSource}
              onChange={(event) => setSelectedSource(event.target.value)}
              className="source-select"
            >
              <option value="all">All Sources</option>
              {sources.map(source => {
                const status = sourceStats[source.key]
                const count = status?.count || 0
                const limited = status?.status === 'error' || status?.status === 'empty'
                return (
                  <option key={source.key} value={source.key} disabled={limited}>
                    {source.name} {count > 0 ? `(${count})` : limited ? `(${status.status})` : ''}
                  </option>
                )
              })}
            </select>
          </div>

          <div className="filter-group">
            <label htmlFor="dewey-news-search">Search:</label>
            <input
              id="dewey-news-search"
              type="text"
              value={searchTerm}
              onChange={(event) => setSearchTerm(event.target.value)}
              placeholder="Search headlines..."
              className="search-input"
            />
            {searchTerm && (
              <button
                className="clear-search-btn"
                onClick={() => setSearchTerm('')}
                title="Clear search"
              >
                X
              </button>
            )}
          </div>
        </div>
      )}

      <div className="news-content">
        {loading && (
          <div className="news-loading">
            <div className="loading-spinner"></div>
            <p>Loading gaming news...</p>
          </div>
        )}

        {error && (
          <div className="news-error">
            <div className="error-icon">!</div>
            <div className="error-message">{error}</div>
            <button className="retry-btn" onClick={view === 'headlines' ? () => loadHeadlines() : loadTrending}>
              Try Again
            </button>
          </div>
        )}

        {!loading && !error && view === 'headlines' && (
          <div className="headlines-list">
            {headlines.length === 0 ? (
              <div className="no-results">
                <p>No headlines found</p>
                {selectedSource !== 'all' && sourceStats[selectedSource]?.count === 0 && (
                  <p className="no-results-hint">
                    This source may be temporarily unavailable or blocked by network filters.
                  </p>
                )}
                {(selectedSource !== 'all' || searchTerm) && (
                  <button
                    className="clear-filters-btn"
                    onClick={() => {
                      setSelectedSource('all')
                      setSearchTerm('')
                    }}
                  >
                    Clear Filters
                  </button>
                )}
              </div>
            ) : (
              headlines.map((headline) => (
                <article key={headline.article_id || headline.url} className="headline-card">
                  <div className="headline-header">
                    <span className="headline-source">{headline.source}</span>
                    <span className="headline-time">{headline.published_relative}</span>
                  </div>
                  <h3 className="headline-title">{headline.title}</h3>
                  {headline.summary && (
                    <p className="headline-summary">
                      {headline.summary.substring(0, 220)}
                      {headline.summary.length > 220 ? '...' : ''}
                    </p>
                  )}
                  {headline.author && (
                    <div className="headline-footer">
                      <span className="headline-author">By {headline.author}</span>
                    </div>
                  )}
                  {headline.categories?.length > 0 && (
                    <div className="headline-categories">
                      {headline.categories.slice(0, 3).map((category, index) => (
                        <span key={`${category}-${index}`} className="category-tag">{category}</span>
                      ))}
                    </div>
                  )}
                  <div className="headline-actions">
                    <button
                      type="button"
                      className="headline-action-btn primary"
                      onClick={(event) => handleArticleAction(event, NEWS_CHAT_ACTIONS.ASK, headline)}
                    >
                      Ask Dewey
                    </button>
                    <button
                      type="button"
                      className="headline-action-btn"
                      onClick={(event) => handleArticleAction(event, NEWS_CHAT_ACTIONS.SUMMARIZE, headline)}
                    >
                      Summarize
                    </button>
                    <button
                      type="button"
                      className="headline-action-btn"
                      onClick={(event) => handleArticleAction(event, NEWS_CHAT_ACTIONS.WHY_IT_MATTERS, headline)}
                    >
                      Why it matters
                    </button>
                    <button
                      type="button"
                      className="headline-action-btn"
                      onClick={(event) => handleArticleAction(event, NEWS_CHAT_ACTIONS.ARCADE_CONNECTION, headline)}
                    >
                      Arcade connection
                    </button>
                    <button
                      type="button"
                      className="headline-action-btn source"
                      onClick={() => openArticle(headline.url)}
                    >
                      Open source
                    </button>
                  </div>
                </article>
              ))
            )}
          </div>
        )}

        {!loading && !error && view === 'trending' && trending && (
          <div className="trending-view">
            <div className="trending-stats">
              <h2>What's Hot in Gaming</h2>
              <p>Analyzed {trending.articles_analyzed} articles from the last {trending.timeframe_hours} hours</p>
            </div>

            <div className="trending-keywords">
              <h3>Trending Keywords</h3>
              <div className="keywords-grid">
                {trending.trending_keywords.slice(0, 15).map((keyword, index) => (
                  <div key={`${keyword.word}-${index}`} className="keyword-chip">
                    <span className="keyword-word">{keyword.word}</span>
                    <span className="keyword-count">{keyword.mentions}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="trending-headlines">
              <h3>Top Stories</h3>
              {trending.top_headlines.slice(0, 10).map((headline, index) => (
                <article key={headline.article_id || headline.url} className="headline-card trending">
                  <div className="trending-rank">#{index + 1}</div>
                  <div className="headline-content">
                    <div className="headline-header">
                      <span className="headline-source">{headline.source}</span>
                      <span className="headline-time">{headline.published_relative}</span>
                    </div>
                    <h3 className="headline-title">{headline.title}</h3>
                    <div className="headline-actions compact">
                      <button
                        type="button"
                        className="headline-action-btn primary"
                        onClick={(event) => handleArticleAction(event, NEWS_CHAT_ACTIONS.ASK, headline)}
                      >
                        Ask Dewey
                      </button>
                      <button
                        type="button"
                        className="headline-action-btn source"
                        onClick={() => openArticle(headline.url)}
                      >
                        Open source
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </div>
        )}
      </div>

      {chatOpen && (
        <NewsChatSidebar
          headlines={headlines}
          visibleArticles={view === 'trending' ? (trending?.top_headlines || headlines) : headlines}
          selectedArticle={selectedArticle}
          initialPrompt={queuedPrompt}
          onInitialPromptConsumed={() => setQueuedPrompt('')}
          onClose={() => setChatOpen(false)}
        />
      )}
    </div>
  )
}

GamingNews.propTypes = {
  onExit: PropTypes.func.isRequired
}
