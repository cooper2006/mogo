/**
 * Bind a Session's durable model choice to the Runtime's current profile.
 *
 * DSH resolves the route for a step from the Session's recorded
 * `model/selection` projection first and only falls back to the live
 * AgentOptions when nothing was recorded (see `Model.current()` in
 * @deepseek-ai/dsh-agent). A rotated Session inherits its predecessor's
 * event seed, and that seed carries the predecessor's `model/selection`
 * event -- so the recorded choice silently wins over the new profile and
 * the kernel asks the model gateway adapter for the OLD model. The adapter
 * only accepts the model its own profile names, so the turn dies with
 * `profile model mismatch: <old model>` before producing any content.
 *
 * Recording the current profile's selection replaces that inherited choice.
 * It is a no-op when the recorded choice already matches.
 *
 * @module model-selection-binding
 */

/**
 * Record `selection` on the Agent behind `handle`.
 *
 * @param handle - A DSH agent handle exposing `agent.model`.
 * @param selection - The route this Runtime's profile names.
 * @returns whether a selection was recorded.
 */
export function bindModelSelection(handle, selection) {
  const provider = String(selection?.provider || '')
  const model = String(selection?.model || '')
  if (!provider || !model) return false
  const target = handle?.agent?.model
  if (target === undefined || typeof target.select !== 'function') return false
  target.select({ provider, model })
  return true
}
