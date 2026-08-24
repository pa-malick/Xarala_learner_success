import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, onSessionCleared, readMentor, readToken, saveSession } from './session'

const MENTOR = { mentor_id: 'papa.malick', nom: 'Papa Malick Thioub', cohortes: ['Dev Web - Dakar 2025'] }

beforeEach(() => { clearSession() })
afterEach(() => { vi.unstubAllGlobals(); clearSession(); vi.restoreAllMocks() })

describe('session mentor', () => {
  it('sans session, rien n’est retourné', () => {
    expect(readToken()).toBeNull()
    expect(readMentor()).toBeNull()
  })

  it('relit le jeton et le profil enregistrés', () => {
    saveSession({ token: 'jeton', mentor: MENTOR })
    expect(readToken()).toBe('jeton')
    expect(readMentor()).toEqual(MENTOR)
  })

  it('la session survit à un rechargement de page', () => {
    saveSession({ token: 'jeton', mentor: MENTOR })
    // Relire depuis le stockage revient a ce que fait un nouveau chargement.
    expect(globalThis.localStorage.getItem('learner-success.token')).toBe('jeton')
  })

  it('effacer la session retire les deux entrées', () => {
    saveSession({ token: 'jeton', mentor: MENTOR })
    clearSession()
    expect(readToken()).toBeNull()
    expect(readMentor()).toBeNull()
  })

  it('notifie les consommateurs quand la session est invalidée', () => {
    const listener = vi.fn()
    const unsubscribe = onSessionCleared(listener)

    clearSession()
    expect(listener).toHaveBeenCalledTimes(1)

    unsubscribe()
    clearSession()
    expect(listener).toHaveBeenCalledTimes(1)
  })

  it('un profil corrompu est traité comme une absence de session', () => {
    globalThis.localStorage.setItem('learner-success.mentor', '{ceci nest pas du JSON')
    expect(readMentor()).toBeNull()
  })

  it('un stockage indisponible ne fait pas tomber l’application', () => {
    // Navigation privee, ou stockage bloque par l'utilisateur : chaque acces
    // leve. L'application doit se comporter comme si personne n'etait connecte.
    const bloque = () => { throw new Error('stockage bloqué') }
    vi.stubGlobal('localStorage', { getItem: bloque, setItem: bloque, removeItem: bloque })

    expect(() => saveSession({ token: 'jeton', mentor: MENTOR })).not.toThrow()
    expect(() => clearSession()).not.toThrow()
    expect(readToken()).toBeNull()
    expect(readMentor()).toBeNull()
  })
})
