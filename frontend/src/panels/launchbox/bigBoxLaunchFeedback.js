export const BIG_BOX_LAUNCH_BOOT_TOAST = 'Launching Big Box; cold start can take a minute'
export const BIG_BOX_LAUNCH_FAILED_TOAST = 'Big Box launch failed; check the chat for details.'
export const BIG_BOX_ALREADY_OPEN_TOAST = 'Big Box is already open'
export const BIG_BOX_LAUNCH_BOOT_TOAST_MS = 7000

export const buildBigBoxLaunchStartToast = () => ({
  message: BIG_BOX_LAUNCH_BOOT_TOAST,
  durationMs: BIG_BOX_LAUNCH_BOOT_TOAST_MS,
})

export const buildBigBoxLaunchFailureToast = () => ({
  message: BIG_BOX_LAUNCH_FAILED_TOAST,
})

export const buildBigBoxLaunchResponseToast = (response = {}) => {
  if (response?.already_running) {
    return { message: BIG_BOX_ALREADY_OPEN_TOAST }
  }
  return null
}
