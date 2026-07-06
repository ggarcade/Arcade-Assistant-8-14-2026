import React from 'react';

const STATUS_ACRONYMS = new Set(['AI', 'API', 'CPU', 'GPU', 'IP', 'LED', 'MAME', 'STT', 'TTS', 'USB', 'WS']);

function formatStatusToken(token) {
    return token.split(/([-/])/).map((part) => {
        if (!part || part === '-' || part === '/') return part;

        const upper = part.toUpperCase();
        if (STATUS_ACRONYMS.has(upper)) return upper;

        return `${part.slice(0, 1).toUpperCase()}${part.slice(1).toLowerCase()}`;
    }).join('');
}

export function formatStatusLabel(value) {
    const cleaned = String(value ?? '')
        .trim()
        .replace(/[.!?\u2026]+$/g, '')
        .replace(/\s+/g, ' ');

    if (!cleaned) return '';

    return `${cleaned.split(' ').map(formatStatusToken).join(' ')}.`;
}

export function StatusLabel({ value, children = null, as: Component = 'span', ...props }) {
    return (
        <Component {...props}>
            {formatStatusLabel(value ?? children)}
        </Component>
    );
}

export default StatusLabel;
