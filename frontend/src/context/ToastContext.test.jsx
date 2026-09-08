import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider, useToast } from './ToastContext'

function ToastTrigger() {
  const { showToast } = useToast()
  return <button type="button" onClick={() => showToast({ message: 'Notification de test.' })}>Afficher le toast</button>
}

function renderToast() {
  return render(<ToastProvider><ToastTrigger /></ToastProvider>)
}

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('ToastProvider', () => {
  it('ferme automatiquement le toast après trois secondes', () => {
    vi.useFakeTimers()
    renderToast()
    fireEvent.click(screen.getByRole('button', { name: 'Afficher le toast' }))
    expect(screen.getByRole('status')).toHaveTextContent('Notification de test.')

    act(() => { vi.advanceTimersByTime(3000) })
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('permet de fermer le toast manuellement', () => {
    renderToast()
    fireEvent.click(screen.getByRole('button', { name: 'Afficher le toast' }))
    fireEvent.click(screen.getByRole('button', { name: 'Fermer la notification' }))
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })
})
