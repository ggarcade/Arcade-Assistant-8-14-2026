import { describe, expect, it } from '@jest/globals'

import {
  NEWS_CHAT_ACTIONS,
  buildNewsActionMessage,
  buildVisibleArticleIds,
  normalizeCitedArticles
} from '../../frontend/src/panels/dewey/news/newsChatUtils.js'

describe('Dewey news chat utilities', () => {
  const article = {
    article_id: 'ign-abc123',
    title: 'Robotron gets a new arcade retrospective',
    source: 'IGN',
    published_relative: '2 hours ago',
    url: 'https://example.test/robotron'
  }

  it('builds article-aware action prompts', () => {
    expect(buildNewsActionMessage(NEWS_CHAT_ACTIONS.SUMMARIZE, article)).toBe(
      'Summarize "Robotron gets a new arcade retrospective" from IGN.'
    )
    expect(buildNewsActionMessage(NEWS_CHAT_ACTIONS.ARCADE_CONNECTION, article)).toContain(
      'back to arcade history'
    )
  })

  it('builds stable visible article ids without duplicates', () => {
    expect(buildVisibleArticleIds([article, article, { id: 'polygon-1' }])).toEqual([
      'ign-abc123',
      'polygon-1'
    ])
  })

  it('normalizes cited articles for rendering', () => {
    expect(normalizeCitedArticles([article, { title: 'Missing ID' }])).toEqual([
      {
        article_id: 'ign-abc123',
        title: 'Robotron gets a new arcade retrospective',
        source: 'IGN',
        published_relative: '2 hours ago',
        url: 'https://example.test/robotron',
        summary: ''
      }
    ])
  })
})
