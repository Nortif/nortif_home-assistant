// Texts of the antenna card in the seven languages of Nortif, chosen from Home Assistant's language (English when
// another). Terms follow the Nortif glossary and the Node-RED widgets; cardinal letters follow the brand guide.

export const LANGUAGES = ['en', 'es', 'de', 'fr', 'it', 'pt', 'ja'] as const;
export type Language = (typeof LANGUAGES)[number];

export interface Texts {
  name: string;
  description: string;
  azimuth: string;
  elevation: string;
  antenna: string;
  target: string;
  cardinals: [string, string, string, string];
  offline: string;
  waiting: string;
  noStation: string;
  go: string;
  stop: string;
  presets: string;
  notFound: string;
  noDrive: string;
  azimuthRange: string;
  elevationRange: string;
  drive: string;
  view: string;
  globe: string;
  rose: string;
  showPresets: string;
  title: string;
}

export const CATALOG: Record<Language, Texts> = {
  en: {
    name: 'Nortif antenna',
    description: 'Azimuth and elevation of a Nortif Drive: point the antenna, presets and Stop.',
    azimuth: 'Azimuth',
    elevation: 'Elevation',
    antenna: 'Antenna',
    target: 'Target',
    cardinals: ['N', 'E', 'S', 'W'],
    offline: 'Drive offline',
    waiting: 'Waiting for the rotator',
    noStation: 'Station position unknown',
    go: 'Go',
    stop: 'Stop',
    presets: 'Presets',
    notFound: 'This Drive is no longer in Home Assistant.',
    noDrive: 'Choose a Drive in the card settings.',
    azimuthRange: 'Enter an azimuth between 0 and 359.9°',
    elevationRange: 'Enter an elevation between 0 and {max}°',
    drive: 'Drive',
    view: 'View',
    globe: 'Polar map',
    rose: 'Compass rose',
    showPresets: 'Show presets',
    title: 'Title',
  },
  es: {
    name: 'Antena Nortif',
    description: 'Acimut y elevación de un Nortif Drive: apunta la antena, presets y Parar.',
    azimuth: 'Acimut',
    elevation: 'Elevación',
    antenna: 'Antena',
    target: 'Objetivo',
    cardinals: ['N', 'E', 'S', 'O'],
    offline: 'Drive desconectado',
    waiting: 'Esperando al rotor',
    noStation: 'Posición de la estación desconocida',
    go: 'Ir',
    stop: 'Parar',
    presets: 'Presets',
    notFound: 'Este Drive ya no está en Home Assistant.',
    noDrive: 'Elige un Drive en los ajustes de la tarjeta.',
    azimuthRange: 'Introduce un acimut entre 0 y 359,9°',
    elevationRange: 'Introduce una elevación entre 0 y {max}°',
    drive: 'Drive',
    view: 'Vista',
    globe: 'Mapa polar',
    rose: 'Rosa de los vientos',
    showPresets: 'Mostrar presets',
    title: 'Título',
  },
  de: {
    name: 'Nortif-Antenne',
    description: 'Azimut und Elevation eines Nortif Drive: Antenne ausrichten, Presets und Stopp.',
    azimuth: 'Azimut',
    elevation: 'Elevation',
    antenna: 'Antenne',
    target: 'Ziel',
    cardinals: ['N', 'O', 'S', 'W'],
    offline: 'Drive offline',
    waiting: 'Warten auf den Rotor',
    noStation: 'Position der Station unbekannt',
    go: 'Los',
    stop: 'Stopp',
    presets: 'Presets',
    notFound: 'Dieser Drive ist nicht mehr in Home Assistant.',
    noDrive: 'Wählen Sie einen Drive in den Karteneinstellungen.',
    azimuthRange: 'Geben Sie einen Azimut zwischen 0 und 359,9° ein',
    elevationRange: 'Geben Sie eine Elevation zwischen 0 und {max}° ein',
    drive: 'Drive',
    view: 'Ansicht',
    globe: 'Polarkarte',
    rose: 'Kompassrose',
    showPresets: 'Presets anzeigen',
    title: 'Titel',
  },
  fr: {
    name: 'Antenne Nortif',
    description: 'Azimut et élévation d’un Nortif Drive : orienter l’antenne, préréglages et arrêt.',
    azimuth: 'Azimut',
    elevation: 'Élévation',
    antenna: 'Antenne',
    target: 'Cible',
    cardinals: ['N', 'E', 'S', 'O'],
    offline: 'Drive hors ligne',
    waiting: 'En attente du rotor',
    noStation: 'Position de la station inconnue',
    go: 'Aller',
    stop: 'Arrêt',
    presets: 'Préréglages',
    notFound: 'Ce Drive n’est plus dans Home Assistant.',
    noDrive: 'Choisissez un Drive dans les réglages de la carte.',
    azimuthRange: 'Saisissez un azimut entre 0 et 359,9°',
    elevationRange: 'Saisissez une élévation entre 0 et {max}°',
    drive: 'Drive',
    view: 'Vue',
    globe: 'Carte polaire',
    rose: 'Rose des vents',
    showPresets: 'Afficher les préréglages',
    title: 'Titre',
  },
  it: {
    name: 'Antenna Nortif',
    description: 'Azimut ed elevazione di un Nortif Drive: punta l’antenna, preset e Ferma.',
    azimuth: 'Azimut',
    elevation: 'Elevazione',
    antenna: 'Antenna',
    target: 'Obiettivo',
    cardinals: ['N', 'E', 'S', 'O'],
    offline: 'Drive offline',
    waiting: 'In attesa del rotore',
    noStation: 'Posizione della stazione sconosciuta',
    go: 'Vai',
    stop: 'Ferma',
    presets: 'Preset',
    notFound: 'Questo Drive non è più in Home Assistant.',
    noDrive: 'Scegli un Drive nelle impostazioni della scheda.',
    azimuthRange: 'Inserisci un azimut tra 0 e 359,9°',
    elevationRange: 'Inserisci un’elevazione tra 0 e {max}°',
    drive: 'Drive',
    view: 'Vista',
    globe: 'Mappa polare',
    rose: 'Rosa dei venti',
    showPresets: 'Mostra i preset',
    title: 'Titolo',
  },
  pt: {
    name: 'Antena Nortif',
    description: 'Azimute e elevação de um Nortif Drive: apontar a antena, predefinições e Parar.',
    azimuth: 'Azimute',
    elevation: 'Elevação',
    antenna: 'Antena',
    target: 'Alvo',
    cardinals: ['N', 'E', 'S', 'O'],
    offline: 'Drive offline',
    waiting: 'A aguardar o rotor',
    noStation: 'Posição da estação desconhecida',
    go: 'Ir',
    stop: 'Parar',
    presets: 'Predefinições',
    notFound: 'Este Drive já não está no Home Assistant.',
    noDrive: 'Escolher um Drive nas definições do cartão.',
    azimuthRange: 'Introduzir um azimute entre 0 e 359,9°',
    elevationRange: 'Introduzir uma elevação entre 0 e {max}°',
    drive: 'Drive',
    view: 'Vista',
    globe: 'Mapa polar',
    rose: 'Rosa dos ventos',
    showPresets: 'Mostrar predefinições',
    title: 'Título',
  },
  ja: {
    name: 'Nortif アンテナ',
    description: 'Nortif Drive の方位角と仰角：アンテナの向き、プリセット、停止。',
    azimuth: '方位角',
    elevation: '仰角',
    antenna: 'アンテナ',
    target: 'ターゲット',
    cardinals: ['北', '東', '南', '西'],
    offline: 'Drive オフライン',
    waiting: 'ローテーターを待っています',
    noStation: 'ステーションの位置が不明です',
    go: '移動',
    stop: '停止',
    presets: 'プリセット',
    notFound: 'この Drive は Home Assistant にもうありません。',
    noDrive: 'カードの設定で Drive を選んでください。',
    azimuthRange: '方位角は 0〜359.9° で入力してください',
    elevationRange: '仰角は 0〜{max}° で入力してください',
    drive: 'Drive',
    view: '表示',
    globe: '極座標マップ',
    rose: 'コンパスローズ',
    showPresets: 'プリセットを表示',
    title: 'タイトル',
  },
};

/** The language of the card for Home Assistant's language tag (`pt-BR` falls back to `pt`, others to English). */
export function languageOf(tag: string | undefined): Language {
  const base = (tag || 'en').toLowerCase().split(/[-_]/)[0];
  return (LANGUAGES as readonly string[]).includes(base) ? (base as Language) : 'en';
}

export function textsFor(tag: string | undefined): Texts {
  return CATALOG[languageOf(tag)];
}
