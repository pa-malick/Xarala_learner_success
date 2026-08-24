// Session du mentor connecte : le jeton et le profil rendus par /auth/login.
//
// Le stockage passe par localStorage pour que rafraichir la page ne deconnecte
// pas. Chaque acces est protege : en navigation privee, ou si l'utilisateur a
// bloque le stockage, lire ou ecrire leve une exception qui ne doit pas faire
// tomber l'application. On se comporte alors comme si personne n'etait connecte.

const TOKEN_KEY = 'learner-success.token'
const MENTOR_KEY = 'learner-success.mentor'
const clearListeners = new Set()

function readItem(key) {
  try { return globalThis.localStorage?.getItem(key) ?? null } catch { return null }
}

function writeItem(key, value) {
  try { globalThis.localStorage?.setItem(key, value) } catch { /* stockage indisponible */ }
}

function removeItem(key) {
  try { globalThis.localStorage?.removeItem(key) } catch { /* stockage indisponible */ }
}

export function readToken() {
  return readItem(TOKEN_KEY)
}

export function readMentor() {
  const serialized = readItem(MENTOR_KEY)
  if (!serialized) return null
  // Une valeur corrompue ne doit pas bloquer l'ecran de connexion : on repart
  // d'une session vide plutot que de laisser l'erreur remonter.
  try { return JSON.parse(serialized) } catch { return null }
}

export function saveSession({ token, mentor }) {
  writeItem(TOKEN_KEY, token)
  writeItem(MENTOR_KEY, JSON.stringify(mentor))
}

export function clearSession() {
  removeItem(TOKEN_KEY)
  removeItem(MENTOR_KEY)
  clearListeners.forEach((listener) => listener())
}

// Les services HTTP peuvent invalider un jeton sans avoir acces au contexte
// React. Cette petite notification permet a AuthProvider de mettre son etat a
// jour immediatement, sans creer un second mecanisme de session.
export function onSessionCleared(listener) {
  clearListeners.add(listener)
  return () => clearListeners.delete(listener)
}
