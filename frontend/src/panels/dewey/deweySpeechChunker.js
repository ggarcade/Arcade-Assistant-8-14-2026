const DEFAULT_MAX_SENTENCES = 6
const DEFAULT_MAX_CHARS = 700
const FIRST_CHUNK_TARGET_CHARS = 160
const LATER_CHUNK_SENTENCE_TARGET = 2

const stripMachineTags = (value = '') => String(value || '')
  .replace(/\[ROUTE:\s*[^\]]+\]/gi, '')
  .replace(/\[MEDIA:\s*\{[^]*?\}\s*\]/gi, '')

const htmlToPlainText = (value = '') => String(value || '')
  .replace(/<br\s*\/?>/gi, '\n')
  .replace(/<\/?[^>]+(>|$)/g, '')
  .replace(/&nbsp;/gi, ' ')
  .replace(/\r/g, '')
  .replace(/\s+/g, ' ')
  .trim()

const trimDeweyFiller = (value = '') => {
  let out = String(value || '').trim()
  if (!out) return ''

  const fillerPatterns = [
    /^that's a great question[!.:\-\s]*/i,
    /^great question[!.:\-\s]*/i,
    /^excellent question[!.:\-\s]*/i,
    /^good question[!.:\-\s]*/i,
    /^absolutely[!.,:\-\s]*/i,
    /^sure[!.,:\-\s]*/i,
    /^well[,!\-\s]*/i
  ]

  for (const re of fillerPatterns) {
    out = out.replace(re, '').trim()
  }

  return out || String(value || '').trim()
}

const trimSpeechToLength = (value = '', maxChars = DEFAULT_MAX_CHARS) => {
  const text = String(value || '').trim()
  if (text.length <= maxChars) return text

  const slice = text.slice(0, Math.max(0, maxChars))
  const lastSpace = slice.lastIndexOf(' ')
  const trimmed = (lastSpace > 80 ? slice.slice(0, lastSpace) : slice).trim()
  return /[.!?]$/.test(trimmed) ? trimmed : `${trimmed}.`
}

const normalizeDelta = (value = '') => htmlToPlainText(stripMachineTags(value))

const joinBuffer = (left = '', right = '') => {
  const a = String(left || '').trim()
  const b = String(right || '').trim()
  if (!a) return b
  if (!b) return a
  return `${a} ${b}`
}

const splitSpeechSentences = (value = '') => (
  String(value || '')
    .match(/[^.!?]+[.!?]+(?:\s|$)|[^.!?]+$/g) || []
).map(part => part.trim()).filter(Boolean)

const countSentences = (value = '') => Math.max(1, splitSpeechSentences(value).length)

// WHY(DEWEY-11 R2): this intentionally simple boundary catches normal arcade
// prose without trying to solve every abbreviation. Dewey only needs quick,
// safe first-audio chunks, not perfect linguistic parsing.
const extractCompleteSentences = (buffer = '', final = false) => {
  const text = String(buffer || '').replace(/\s+/g, ' ').trim()
  if (!text) return { sentences: [], rest: '' }

  const sentences = []
  let start = 0
  const boundaryRe = /[.!?](?=\s+(?:["'“‘(]?[A-Z0-9]))/g
  let match
  while ((match = boundaryRe.exec(text)) !== null) {
    const end = match.index + 1
    const sentence = text.slice(start, end).trim()
    if (sentence) sentences.push(sentence)
    start = end
  }

  let rest = text.slice(start).trim()
  if ((final || /[.!?]$/.test(rest)) && rest) {
    sentences.push(rest)
    rest = ''
  }

  return { sentences, rest }
}

const takeFirstChunkAtWordBoundary = (buffer = '', targetChars = FIRST_CHUNK_TARGET_CHARS) => {
  const text = String(buffer || '').replace(/\s+/g, ' ').trim()
  if (text.length <= targetChars) return { chunk: text, rest: '' }

  const slice = text.slice(0, targetChars)
  const lastSpace = slice.lastIndexOf(' ')
  const cutAt = lastSpace > 80 ? lastSpace : targetChars
  const chunk = text.slice(0, cutAt).trim()
  return {
    chunk,
    rest: text.slice(cutAt).trim()
  }
}

export function createDeweySpeechChunker({
  maxSentences = DEFAULT_MAX_SENTENCES,
  maxChars = DEFAULT_MAX_CHARS,
  firstChunkTargetChars = FIRST_CHUNK_TARGET_CHARS
} = {}) {
  let buffer = ''
  let emittedFirstChunk = false
  let sentencesUsed = 0
  let charsUsed = 0
  let closed = false

  const emitText = (rawText, sentenceCount = countSentences(rawText)) => {
    if (closed) return ''
    const separatorChars = charsUsed > 0 ? 1 : 0
    const remainingChars = Math.max(0, maxChars - charsUsed - separatorChars)
    const remainingSentences = Math.max(0, maxSentences - sentencesUsed)
    if (remainingChars <= 0 || remainingSentences <= 0) {
      closed = true
      return ''
    }

    const trimmed = emittedFirstChunk ? String(rawText || '').trim() : trimDeweyFiller(rawText)
    const limited = trimSpeechToLength(trimmed, remainingChars)
    if (!limited) return ''

    charsUsed += separatorChars + limited.length
    sentencesUsed += Math.min(sentenceCount, remainingSentences)
    emittedFirstChunk = true
    if (charsUsed >= maxChars || sentencesUsed >= maxSentences) {
      closed = true
    }
    return limited
  }

  const drain = (final = false) => {
    const chunks = []
    while (!closed) {
      if (!emittedFirstChunk) {
        const { sentences, rest } = extractCompleteSentences(buffer, final)
        if (sentences.length > 0) {
          const [first, ...remaining] = sentences
          buffer = joinBuffer(remaining.join(' '), rest)
          const chunk = emitText(first, 1)
          if (chunk) chunks.push(chunk)
          continue
        }

        if (!final && buffer.length >= firstChunkTargetChars) {
          const { chunk: firstChunk, rest: remaining } = takeFirstChunkAtWordBoundary(buffer, firstChunkTargetChars)
          buffer = remaining
          const chunk = emitText(firstChunk, countSentences(firstChunk))
          if (chunk) chunks.push(chunk)
          continue
        }

        if (final && buffer.trim()) {
          const chunk = emitText(buffer, countSentences(buffer))
          buffer = ''
          if (chunk) chunks.push(chunk)
          continue
        }

        break
      }

      const { sentences, rest } = extractCompleteSentences(buffer, final)
      const shouldEmit = sentences.length >= LATER_CHUNK_SENTENCE_TARGET || (final && sentences.length > 0)
      if (!shouldEmit) {
        buffer = joinBuffer(sentences.join(' '), rest)
        break
      }

      const remainingSentences = Math.max(0, maxSentences - sentencesUsed)
      const takeCount = Math.min(3, sentences.length, remainingSentences)
      if (takeCount <= 0) {
        closed = true
        break
      }
      const taken = sentences.slice(0, takeCount)
      const leftover = sentences.slice(takeCount)
      buffer = joinBuffer(leftover.join(' '), rest)
      const chunk = emitText(taken.join(' '), taken.length)
      if (chunk) chunks.push(chunk)
    }
    return chunks
  }

  return {
    push(delta) {
      if (closed) return []
      const normalized = normalizeDelta(delta)
      if (!normalized) return []
      buffer = joinBuffer(buffer, normalized)
      return drain(false)
    },

    finish() {
      return drain(true)
    },

    getState() {
      return {
        buffer,
        emittedFirstChunk,
        sentencesUsed,
        charsUsed,
        closed
      }
    }
  }
}

export const DEWEY_SPEECH_CHUNKER_LIMITS = {
  maxSentences: DEFAULT_MAX_SENTENCES,
  maxChars: DEFAULT_MAX_CHARS,
  firstChunkTargetChars: FIRST_CHUNK_TARGET_CHARS
}
