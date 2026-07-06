import { useState, useRef, useEffect, useCallback } from 'react'
import { buildStandardHeaders } from '../../../utils/identity'
import { speakAsDewey, stopSpeaking as stopTtsSpeaking } from '../../../services/ttsClient'
import { ensureQuietBeforeListen } from '../../_kit/voiceGuards'
import {
  buildVisibleArticleIds,
  getArticleId,
  normalizeCitedArticles
} from './newsChatUtils'

const NEWS_CHAT_PANEL = 'dewey-news-chat'
const DEWEY_NEWS_CHAT_ENDPOINT = '/api/local/dewey/news/chat'

function voiceWarningForSpeechError(error) {
  if (error === 'not-allowed' || error === 'service-not-allowed') {
    return 'Microphone permission denied. Please allow microphone access.'
  }
  if (error === 'no-speech') {
    return 'No speech detected'
  }
  return 'Voice input failed. Try again when you are ready.'
}

function normalizeOptions(options) {
  if (Array.isArray(options)) {
    return {
      headlines: options,
      visibleArticles: options,
      selectedArticle: null
    }
  }

  return {
    headlines: options?.headlines || [],
    visibleArticles: options?.visibleArticles || options?.headlines || [],
    selectedArticle: options?.selectedArticle || null
  }
}

export default function useNewsChat(options = {}) {
  const { headlines, visibleArticles, selectedArticle } = normalizeOptions(options)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [warning, setWarning] = useState('')
  const scrollRef = useRef(null)
  const recognitionRef = useRef(null)
  const sendingRef = useRef(false)
  const ttsEnabledRef = useRef(true)

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages])

  useEffect(() => {
    return () => {
      stopTtsSpeaking()
    }
  }, [])

  const stopSpeaking = useCallback(() => {
    stopTtsSpeaking()
    setIsSpeaking(false)
  }, [])

  const speakResponse = useCallback(async (text) => {
    if (!ttsEnabledRef.current || !text) return

    try {
      stopSpeaking()
      setIsSpeaking(true)
      await speakAsDewey(text.slice(0, 500))
    } catch (err) {
      console.warn('[NewsChat TTS] Error:', err)
    } finally {
      setIsSpeaking(false)
    }
  }, [stopSpeaking])

  const sendMessage = useCallback(async (text) => {
    const trimmed = String(text || '').trim()
    if (!trimmed || loading || sendingRef.current) return

    sendingRef.current = true
    setMessages(prev => [...prev, { role: 'user', text: trimmed, ts: Date.now() }])
    setInput('')
    setLoading(true)

    try {
      const conversationHistory = messages.slice(-8).map(message => ({
        role: message.role === 'user' ? 'user' : 'assistant',
        content: message.text
      }))

      const res = await fetch(DEWEY_NEWS_CHAT_ENDPOINT, {
        method: 'POST',
        headers: buildStandardHeaders({
          panel: NEWS_CHAT_PANEL,
          scope: 'state',
          extraHeaders: { 'Content-Type': 'application/json' }
        }),
        body: JSON.stringify({
          message: trimmed,
          user_name: 'Guest',
          conversation_history: conversationHistory,
          selected_article_id: getArticleId(selectedArticle) || null,
          visible_article_ids: buildVisibleArticleIds(visibleArticles.length ? visibleArticles : headlines)
        })
      })

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}))
        throw new Error(errData.error || errData.detail || `Chat failed: ${res.status}`)
      }

      if (!res.body) {
        throw new Error('Dewey news chat stream missing response body')
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let reply = ''
      let citedArticles = []

      const processLine = (line) => {
        const payload = line.slice(6)
        try {
          const parsed = JSON.parse(payload)
          if (parsed?.delta) {
            reply += String(parsed.delta)
          }
          if (parsed?.done) {
            citedArticles = normalizeCitedArticles(parsed.cited_articles)
          }
        } catch {
          reply += payload
        }
      }

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        const events = buffer.split('\n\n')
        buffer = events.pop() || ''

        for (const event of events) {
          const lines = event.split('\n').filter(line => line.startsWith('data: '))
          for (const line of lines) processLine(line)
        }
      }

      buffer += decoder.decode()
      if (buffer.trim()) {
        const lines = buffer.split('\n').filter(line => line.startsWith('data: '))
        for (const line of lines) processLine(line)
      }

      const assistantText = reply.trim() || "Sorry, I couldn't process that."
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          text: assistantText,
          citedArticles,
          ts: Date.now()
        }
      ])
      speakResponse(assistantText)
    } catch (err) {
      console.error('[NewsChat] Error:', err)
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          text: `Dewey is having some trouble with the news desk: ${err.message}.`,
          citedArticles: [],
          ts: Date.now()
        }
      ])
    } finally {
      setLoading(false)
      sendingRef.current = false
    }
  }, [headlines, loading, messages, selectedArticle, speakResponse, visibleArticles])

  const toggleMic = useCallback(() => {
    if (isRecording) {
      recognitionRef.current?.stop()
      setIsRecording(false)
      return
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SpeechRecognition) {
      console.warn('[NewsChat] SpeechRecognition not supported')
      setWarning('Voice input is not supported in this browser.')
      return
    }

    const recognition = new SpeechRecognition()
    recognition.continuous = false
    recognition.interimResults = false
    recognition.lang = 'en-US'

    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript
      if (transcript.trim()) {
        setInput(transcript)
        setWarning('')
      }
      setIsRecording(false)
    }

    recognition.onerror = (event) => {
      console.error('[NewsChat] Speech recognition error:', event.error)
      setWarning(voiceWarningForSpeechError(event?.error))
      setIsRecording(false)
    }

    recognition.onend = () => {
      setIsRecording(false)
    }

    recognitionRef.current = recognition
    ensureQuietBeforeListen({ stopSpeaking }, null, 'Dewey news voice input')
    recognition.start()
    setWarning('')
    setIsRecording(true)
  }, [isRecording, stopSpeaking])

  return {
    messages,
    input,
    setInput,
    loading,
    sendMessage,
    scrollRef,
    isRecording,
    toggleMic,
    wsConnected: null,
    warning,
    isSpeaking,
    stopSpeaking,
    ttsEnabled: ttsEnabledRef.current,
    setTtsEnabled: (value) => {
      ttsEnabledRef.current = Boolean(value)
    }
  }
}
