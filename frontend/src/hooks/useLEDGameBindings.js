/**
 * useLEDGameBindings — manages game search, game-to-profile binding state and CRUD.
 * Extracted from LEDBlinkyPanel.jsx.
 */
import { useState, useCallback, useEffect, useRef } from 'react'
import {
    searchLaunchBoxGames,
    fetchGameProfile,
    fetchAllGameProfiles,
    previewGameProfileBinding,
    applyGameProfileBinding,
    deleteGameProfileBinding
} from '../services/ledBlinkyClient'

export function useLEDGameBindings({ showToast, activeMode, activeProfile, enabled = false }) {
    const [gameSearchTerm, setGameSearchTerm] = useState('')
    const [gameResults, setGameResults] = useState([])
    const [isLoadingGames, setIsLoadingGames] = useState(false)
    const [selectedGame, setSelectedGame] = useState(null)
    const [selectedGameBinding, setSelectedGameBinding] = useState(null)
    const [selectedGameProfileName, setSelectedGameProfileName] = useState('')
    const [gameBindingsIndex, setGameBindingsIndex] = useState({})
    const [bindingPreview, setBindingPreview] = useState(null)
    const [bindingBackupPath, setBindingBackupPath] = useState(null)
    const [lastBindingPreviewKey, setLastBindingPreviewKey] = useState(null)
    const [bindingPreviewId, setBindingPreviewId] = useState(null)
    const [clearPreviewId, setClearPreviewId] = useState(null)
    const [isPreviewingBinding, setIsPreviewingBinding] = useState(false)
    const [isApplyingBinding, setIsApplyingBinding] = useState(false)
    const [isClearingBinding, setIsClearingBinding] = useState(false)
    const [isLoadingBinding, setIsLoadingBinding] = useState(false)

    const gameSearchQueryRef = useRef('')
    const canLoadAdvancedBindings = enabled && activeMode === 'profiles'

    const loadGameBindings = useCallback(async () => {
        if (!canLoadAdvancedBindings) return
        try {
            const response = await fetchAllGameProfiles(activeProfile?.id)
            const bindings = Array.isArray(response?.bindings) ? response.bindings : []
            const index = {}
            bindings.forEach(binding => {
                if (binding?.game_id) {
                    index[binding.game_id] = binding
                }
            })
            setGameBindingsIndex(index)
        } catch (err) {
            const message = err?.error || err?.message || 'Failed to load LED game profiles'
            showToast(message, 'error')
        }
    }, [activeProfile?.id, canLoadAdvancedBindings, showToast])

    useEffect(() => {
        if (canLoadAdvancedBindings) {
            loadGameBindings()
        }
    }, [canLoadAdvancedBindings, loadGameBindings])

    useEffect(() => {
        setBindingPreview(null)
        setBindingBackupPath(null)
        setLastBindingPreviewKey(null)
        setBindingPreviewId(null)
        setClearPreviewId(null)
    }, [activeProfile?.id, selectedGame?.id, selectedGameProfileName])

    // Update game results when bindings index changes
    useEffect(() => {
        setGameResults(prev =>
            prev.map(game => ({
                ...game,
                assigned_profile: gameBindingsIndex[game.id] || null
            }))
        )
    }, [gameBindingsIndex])

    const loadGameResults = useCallback(
        async (query = '') => {
            if (!canLoadAdvancedBindings) return
            setIsLoadingGames(true)
            gameSearchQueryRef.current = query
            try {
                const response = await searchLaunchBoxGames({ query, limit: 50 })
                const games = Array.isArray(response?.games) ? response.games : []
                const augmented = games.map((game) => ({
                    ...game,
                    assigned_profile: gameBindingsIndex[game.id] || null
                }))
                setGameResults(augmented)
                if (selectedGame) {
                    const updatedSelection = augmented.find(game => game.id === selectedGame.id)
                    if (updatedSelection) {
                        setSelectedGame(updatedSelection)
                    }
                }
            } catch (err) {
                const message = err?.error || err?.message || 'Failed to load LaunchBox games'
                showToast(message, 'error')
            } finally {
                setIsLoadingGames(false)
            }
        },
        [canLoadAdvancedBindings, gameBindingsIndex, selectedGame, showToast]
    )

    useEffect(() => {
        if (canLoadAdvancedBindings && !isLoadingGames && gameResults.length === 0) {
            loadGameResults('')
        }
    }, [canLoadAdvancedBindings, gameResults.length, isLoadingGames, loadGameResults])

    const handleSearchGames = useCallback(() => {
        loadGameResults(gameSearchTerm.trim())
    }, [gameSearchTerm, loadGameResults])

    const handleGameSearchKeyDown = useCallback(
        (event) => {
            if (event.key === 'Enter') {
                event.preventDefault()
                handleSearchGames()
            }
        },
        [handleSearchGames]
    )

    const handleSelectGame = useCallback(
        async (game) => {
            setSelectedGame(game)
            setSelectedGameBinding(null)
            setBindingPreview(null)
            setBindingBackupPath(null)
            setLastBindingPreviewKey(null)
            setIsLoadingBinding(true)
            try {
                const response = await fetchGameProfile(game.id, activeProfile?.id)
                if (response?.game) {
                    setSelectedGame(response.game)
                }
                const binding = response?.binding || null
                setSelectedGameBinding(binding)
                setSelectedGameProfileName(binding?.profile_name || gameBindingsIndex[game.id]?.profile_name || '')
            } catch (err) {
                const message = err?.error || err?.message || 'Failed to load game profile'
                showToast(message, 'error')
            } finally {
                setIsLoadingBinding(false)
            }
        },
        [activeProfile?.id, gameBindingsIndex, showToast]
    )

    const handlePreviewGameProfile = useCallback(async () => {
        if (!selectedGame) {
            showToast('Select a LaunchBox game first', 'error')
            return
        }
        if (!selectedGameProfileName) {
            showToast('Choose a profile to preview', 'error')
            return
        }
        setIsPreviewingBinding(true)
        try {
            const response = await previewGameProfileBinding({
                gameId: selectedGame.id,
                profileName: selectedGameProfileName,
                userProfileId: activeProfile?.id,
                userProfileName: activeProfile?.name,
            })
            setBindingPreview(response?.preview || null)
            setBindingPreviewId(response?.preview_id || null)
            setBindingBackupPath(null)
            setLastBindingPreviewKey(`${selectedGame.id}:${selectedGameProfileName}`)
            showToast(response?.message || 'Game lighting preview ready. Review it before publishing.', 'success')
        } catch (err) {
            const message = err?.error || err?.message || 'Failed to preview binding'
            showToast(message, 'error')
        } finally {
            setIsPreviewingBinding(false)
        }
    }, [activeProfile?.id, activeProfile?.name, selectedGame, selectedGameProfileName, showToast])

    const handleApplyGameProfile = useCallback(async () => {
        if (!selectedGame) {
            showToast('Select a LaunchBox game first', 'error')
            return
        }
        if (!selectedGameProfileName) {
            showToast('Choose a profile to assign', 'error')
            return
        }
        const previewKey = `${selectedGame.id}:${selectedGameProfileName}`
        if (lastBindingPreviewKey !== previewKey) {
            showToast('Preview the binding before applying', 'error')
            return
        }
        if (!bindingPreviewId) {
            showToast('Preview the binding before applying', 'error')
            return
        }
        setIsApplyingBinding(true)
        try {
            const response = await applyGameProfileBinding({
                gameId: selectedGame.id,
                profileName: selectedGameProfileName,
                userProfileId: activeProfile?.id,
                userProfileName: activeProfile?.name,
                previewId: bindingPreviewId,
            })
            const binding = {
                game_id: selectedGame.id,
                title: selectedGame.title,
                platform: selectedGame.platform,
                profile_name: selectedGameProfileName,
                user_profile_id: activeProfile?.id,
                user_profile_name: activeProfile?.name,
            }
            setBindingBackupPath(response?.backups || null)
            setSelectedGameBinding(binding)
            setGameBindingsIndex(prev => ({ ...prev, [selectedGame.id]: binding }))
            setLastBindingPreviewKey(previewKey)
            setBindingPreviewId(null)
            showToast(response?.message || `Published ${selectedGameProfileName} for ${selectedGame.title}`, 'success')
        } catch (err) {
            const message = err?.error || err?.message || 'Failed to assign LED profile'
            showToast(message, 'error')
        } finally {
            setIsApplyingBinding(false)
        }
    }, [activeProfile?.id, activeProfile?.name, bindingPreviewId, lastBindingPreviewKey, selectedGame, selectedGameProfileName, showToast])

    const handleClearGameProfile = useCallback(async () => {
        if (!selectedGame) {
            showToast('Select a LaunchBox game first', 'error')
            return
        }
        if (!selectedGameBinding) {
            showToast('This game is not assigned to a profile', 'error')
            return
        }
        setIsClearingBinding(true)
        try {
            const response = await deleteGameProfileBinding(selectedGame.id, {
                userProfileId: activeProfile?.id,
                userProfileName: activeProfile?.name,
                previewId: clearPreviewId,
            })
            if (!clearPreviewId) {
                setClearPreviewId(response?.preview_id || null)
                setBindingPreview(response)
                showToast(response?.message || 'Removal preview ready. Click remove again to confirm.', 'success')
                return
            }
            setGameBindingsIndex(prev => {
                const next = { ...prev }
                delete next[selectedGame.id]
                return next
            })
            setSelectedGameBinding(null)
            setSelectedGameProfileName('')
            setBindingPreview(null)
            setBindingBackupPath(response?.backups || null)
            setLastBindingPreviewKey(null)
            setClearPreviewId(null)
            showToast(response?.message || `Removed saved LED lighting for ${selectedGame.title}`, 'success')
        } catch (err) {
            const message = err?.error || err?.message || 'Failed to remove assignment'
            showToast(message, 'error')
        } finally {
            setIsClearingBinding(false)
        }
    }, [activeProfile?.id, activeProfile?.name, clearPreviewId, selectedGame, selectedGameBinding, showToast])

    // Derived
    const bindingRequestKey = selectedGame && selectedGameProfileName ? `${selectedGame.id}:${selectedGameProfileName}` : null
    const canPreviewBinding = Boolean(selectedGame && selectedGameProfileName && !isPreviewingBinding && !isLoadingBinding)
    const canApplyBinding =
        Boolean(bindingPreview && bindingRequestKey && lastBindingPreviewKey === bindingRequestKey && !isApplyingBinding)
    const canClearBinding = Boolean(selectedGameBinding && !isClearingBinding)

    return {
        gameSearchTerm,
        setGameSearchTerm,
        gameResults,
        isLoadingGames,
        selectedGame,
        selectedGameBinding,
        selectedGameProfileName,
        setSelectedGameProfileName,
        gameBindingsIndex,
        bindingPreview,
        bindingBackupPath,
        bindingPreviewId,
        clearPreviewId,
        lastBindingPreviewKey,
        isPreviewingBinding,
        isApplyingBinding,
        isClearingBinding,
        isLoadingBinding,
        bindingRequestKey,
        canPreviewBinding,
        canApplyBinding,
        canClearBinding,
        loadGameBindings,
        loadGameResults,
        handleSearchGames,
        handleGameSearchKeyDown,
        handleSelectGame,
        handlePreviewGameProfile,
        handleApplyGameProfile,
        handleClearGameProfile
    }
}
