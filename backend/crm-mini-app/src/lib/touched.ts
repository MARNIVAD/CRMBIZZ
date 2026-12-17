import { useEffect, useRef } from 'react'

// telegram-ui's Input/Textarea consume `onBlur` for their own wrapper <label> and never pass it to the
// native element, so a React onBlur prop on them does not fire. This attaches a native `blur` listener
// to the element itself. Returns a ref to put on the Input/Textarea.
export function useOnBlur<T extends HTMLElement>(onBlur: () => void) {
  const ref = useRef<T | null>(null)
  const handler = useRef(onBlur)

  useEffect(() => {
    handler.current = onBlur
  })

  useEffect(() => {
    const element = ref.current
    if (element === null) return
    const listener = () => handler.current()
    element.addEventListener('blur', listener)
    return () => element.removeEventListener('blur', listener)
  }, [])

  return ref
}
