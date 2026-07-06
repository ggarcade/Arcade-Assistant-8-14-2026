import React, { useEffect, useRef } from 'react'
import PropTypes from 'prop-types'
import { getMicButtonState } from '../../_kit/EngineeringBaySidebar'
import useNewsChat from './useNewsChat'
import {
  NEWS_CHAT_ACTIONS,
  buildNewsActionMessage
} from './newsChatUtils'
import './NewsChatSidebar.css'

function ArticleSourceCard({ article }) {
  if (!article) return null

  const openSource = () => {
    if (article.url) {
      window.open(article.url, '_blank', 'noopener,noreferrer')
    }
  }

  return (
    <div className="news-chat-article-card">
      <div className="article-card-meta">
        <span>{article.source || 'Unknown source'}</span>
        <span>{article.published_relative || 'Unknown time'}</span>
      </div>
      <div className="article-card-title">{article.title}</div>
      {article.summary && (
        <div className="article-card-summary">{article.summary}</div>
      )}
      {article.url && (
        <button type="button" className="article-card-link" onClick={openSource}>
          Open source
        </button>
      )}
    </div>
  )
}

ArticleSourceCard.propTypes = {
  article: PropTypes.shape({
    title: PropTypes.string,
    source: PropTypes.string,
    published_relative: PropTypes.string,
    summary: PropTypes.string,
    url: PropTypes.string
  })
}

export default function NewsChatSidebar({
  headlines,
  visibleArticles,
  selectedArticle,
  initialPrompt,
  onInitialPromptConsumed,
  onClose
}) {
  const {
    messages,
    input,
    setInput,
    loading,
    sendMessage,
    scrollRef,
    isRecording,
    toggleMic,
    wsConnected,
    warning,
    isSpeaking,
    stopSpeaking
  } = useNewsChat({ headlines, visibleArticles, selectedArticle })
  const consumedPromptRef = useRef('')

  useEffect(() => {
    if (!initialPrompt || consumedPromptRef.current === initialPrompt) return
    consumedPromptRef.current = initialPrompt
    sendMessage(initialPrompt)
    onInitialPromptConsumed?.()
  }, [initialPrompt, onInitialPromptConsumed, sendMessage])

  const handleSubmit = (event) => {
    event.preventDefault()
    sendMessage(input)
  }
  const micButtonState = getMicButtonState({
    isRecording,
    isBusy: loading || isSpeaking,
    busyReason: isSpeaking ? 'Dewey is speaking' : 'Dewey is checking the news desk',
  })
  const voiceReliabilityText = warning || (wsConnected === false ? 'Voice connecting' : 'Voice ready')
  const voiceReliabilityClass = warning || wsConnected === false ? 'is-warning' : 'is-ready'

  const sendArticleAction = (action) => {
    if (!selectedArticle) return
    sendMessage(buildNewsActionMessage(action, selectedArticle))
  }

  return (
    <div className="news-chat-sidebar">
      <div className="news-chat-header">
        <div>
          <h3>Chat with Dewey</h3>
          <span>Latest News desk</span>
        </div>
        <div className="news-chat-header-actions">
          {isSpeaking && (
            <button type="button" className="news-chat-stop-audio" onClick={stopSpeaking}>
              Stop audio
            </button>
          )}
          <button type="button" className="news-chat-close" onClick={onClose} title="Close chat">
            X
          </button>
        </div>
      </div>

      {selectedArticle && (
        <div className="news-chat-context">
          <ArticleSourceCard article={selectedArticle} />
          <div className="news-chat-quick-actions">
            <button type="button" onClick={() => sendArticleAction(NEWS_CHAT_ACTIONS.SUMMARIZE)}>
              Summarize
            </button>
            <button type="button" onClick={() => sendArticleAction(NEWS_CHAT_ACTIONS.WHY_IT_MATTERS)}>
              Why it matters
            </button>
            <button type="button" onClick={() => sendArticleAction(NEWS_CHAT_ACTIONS.ARCADE_CONNECTION)}>
              Arcade connection
            </button>
          </div>
        </div>
      )}

      <div className="news-chat-messages" ref={scrollRef}>
        {messages.length === 0 && (
          <div className="news-chat-empty">
            <span className="empty-icon">D</span>
            Ask Dewey about the current headlines.
            <span className="empty-hint">Try: "Summarize the top stories" or "What's trending?"</span>
          </div>
        )}
        {messages.map((message, index) => (
          <div key={`${message.ts || index}-${index}`} className={`news-chat-bubble ${message.role}`}>
            <div>{message.text}</div>
            {message.role === 'assistant' && message.citedArticles?.length > 0 && (
              <div className="news-chat-citations">
                {message.citedArticles.map(article => (
                  <ArticleSourceCard key={article.article_id} article={article} />
                ))}
              </div>
            )}
          </div>
        ))}
        {loading && (
          <div className="typing-indicator">Dewey is checking the news desk...</div>
        )}
      </div>

      <div className={`news-chat-voice-status ${voiceReliabilityClass}`} aria-live="polite">
        <span className="news-chat-voice-dot" aria-hidden="true" />
        <span>{voiceReliabilityText}</span>
      </div>

      <form className="news-chat-input-area" onSubmit={handleSubmit}>
        <button
          type="button"
          className={[
            'news-chat-mic',
            isRecording ? 'recording' : '',
            micButtonState.isBusy ? 'is-loading' : '',
          ].filter(Boolean).join(' ')}
          onClick={toggleMic}
          disabled={micButtonState.disabled}
          aria-busy={micButtonState.ariaBusy}
          title={micButtonState.title}
          aria-label={micButtonState.ariaLabel}
        >
          {micButtonState.label}
        </button>
        <input
          type="text"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder={isRecording ? 'Listening...' : 'Ask about these headlines...'}
          disabled={loading || isRecording}
          autoFocus
        />
        <button type="submit" className="news-chat-send" disabled={loading || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  )
}

NewsChatSidebar.propTypes = {
  headlines: PropTypes.arrayOf(PropTypes.object),
  visibleArticles: PropTypes.arrayOf(PropTypes.object),
  selectedArticle: PropTypes.object,
  initialPrompt: PropTypes.string,
  onInitialPromptConsumed: PropTypes.func,
  onClose: PropTypes.func.isRequired
}

NewsChatSidebar.defaultProps = {
  headlines: [],
  visibleArticles: [],
  selectedArticle: null,
  initialPrompt: '',
  onInitialPromptConsumed: null
}
