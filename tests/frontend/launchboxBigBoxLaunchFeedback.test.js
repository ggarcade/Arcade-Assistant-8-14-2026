import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from '@jest/globals'
import {
  BIG_BOX_LAUNCH_BOOT_TOAST_MS,
  BIG_BOX_LAUNCH_FAILED_TOAST,
  BIG_BOX_ALREADY_OPEN_TOAST,
  buildBigBoxLaunchFailureToast,
  buildBigBoxLaunchResponseToast,
  buildBigBoxLaunchStartToast,
} from '../../frontend/src/panels/launchbox/bigBoxLaunchFeedback.js'

const __filename = fileURLToPath(import.meta.url)
const repoRoot = path.resolve(path.dirname(__filename), '..', '..')
const launchBoxPanelSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'launchbox', 'LaunchBoxPanel.jsx'),
  'utf8',
)

describe('LoRa Big Box launch feedback', () => {
  it('shows the immediate cold-start toast long enough to be useful', () => {
    expect(buildBigBoxLaunchStartToast()).toEqual({
      message: 'Launching Big Box — cold start can take a minute',
      durationMs: BIG_BOX_LAUNCH_BOOT_TOAST_MS,
    })
  })

  it('uses the same failure toast for all launch request failures', () => {
    expect(buildBigBoxLaunchFailureToast()).toEqual({
      message: BIG_BOX_LAUNCH_FAILED_TOAST,
    })
  })

  it('replaces the boot toast when the backend says Big Box is already open', () => {
    expect(buildBigBoxLaunchResponseToast({ success: true, already_running: true })).toEqual({
      message: BIG_BOX_ALREADY_OPEN_TOAST,
    })
    expect(buildBigBoxLaunchResponseToast({ success: true })).toBeNull()
  })

  it('wires launchPegasus to immediate, failure, and already-open toast decisions', () => {
    expect(launchBoxPanelSource).toContain('buildBigBoxLaunchStartToast')
    expect(launchBoxPanelSource).toContain('showToast(startToast.message, startToast.durationMs)')
    expect(launchBoxPanelSource).toContain('buildBigBoxLaunchFailureToast')
    expect(launchBoxPanelSource).toContain('buildBigBoxLaunchResponseToast')
  })
})
