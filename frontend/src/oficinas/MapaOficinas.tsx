import "leaflet/dist/leaflet.css";

import * as L from "leaflet";
import { useEffect, useRef } from "react";

import type { Oficina } from "../api/tipos";

interface Props {
  centro: { lat: number; lon: number } | null;
  oficinas: Oficina[];
  selecionada: string | null;
  onSelecionar: (id: string) => void;
}

// Os mapas do próprio OpenStreetMap; o tema escuro vem do CSS (.mapa .leaflet-tile-pane)
const AZULEJOS = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const CREDITO = '&copy; <a href="https://www.openstreetmap.org/copyright">colaboradores do OpenStreetMap</a>';
const ZOOM_INICIAL = 14;

/** Pino numerado, desenhado em CSS: sem imagem e sem estilo inline (a CSP não deixa). */
function pino(numero: number, ativo: boolean): L.DivIcon {
  return L.divIcon({
    className: ativo ? "pino pino-ativo" : "pino",
    html: `<span>${String(numero)}</span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

const VOCE = L.divIcon({ className: "pino-voce", iconSize: [18, 18], iconAnchor: [9, 9] });

/** O mapa com um pino por oficina. Clicar num pino seleciona a oficina na lista. */
export function MapaOficinas({ centro, oficinas, selecionada, onSelecionar }: Readonly<Props>) {
  const caixa = useRef<HTMLDivElement>(null);
  const mapa = useRef<L.Map | null>(null);
  const camada = useRef<L.LayerGroup | null>(null);
  const pinos = useRef(new Map<string, L.Marker>());
  const aoSelecionar = useRef(onSelecionar);
  useEffect(() => {
    aoSelecionar.current = onSelecionar;
  }, [onSelecionar]);

  // Cria o mapa uma vez só
  useEffect(() => {
    if (!caixa.current) return;
    const novo = L.map(caixa.current, { zoomControl: true, attributionControl: true });
    novo.attributionControl.setPrefix(false);
    L.tileLayer(AZULEJOS, {
      maxZoom: 19,
      attribution: CREDITO,
      // A política dos mapas do OpenStreetMap pede o Referer, que o site desliga no resto
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(novo);
    camada.current = L.layerGroup().addTo(novo);
    mapa.current = novo;
    return () => {
      novo.remove();
      mapa.current = null;
    };
  }, []);

  // Um pino por oficina, e o mapa enquadra todas
  useEffect(() => {
    const atual = mapa.current;
    const grupo = camada.current;
    if (!atual || !grupo) return;
    grupo.clearLayers();
    pinos.current.clear();
    const pontos: L.LatLngExpression[] = [];
    if (centro) {
      L.marker([centro.lat, centro.lon], { icon: VOCE, keyboard: false, interactive: false }).addTo(grupo);
      pontos.push([centro.lat, centro.lon]);
    }
    oficinas.forEach((oficina, i) => {
      const marcador = L.marker([oficina.lat, oficina.lon], {
        icon: pino(i + 1, false),
        title: oficina.nome,
        alt: oficina.nome,
      });
      marcador.on("click", () => {
        aoSelecionar.current(oficina.id);
      });
      marcador.addTo(grupo);
      pinos.current.set(oficina.id, marcador);
      pontos.push([oficina.lat, oficina.lon]);
    });
    if (pontos.length > 1) atual.fitBounds(L.latLngBounds(pontos), { padding: [36, 36], maxZoom: 16 });
    else if (pontos.length === 1) atual.setView(pontos[0] as L.LatLngExpression, ZOOM_INICIAL);
  }, [centro, oficinas]);

  // A selecionada acende e o mapa vai até ela
  useEffect(() => {
    oficinas.forEach((oficina, i) => {
      const ativo = oficina.id === selecionada;
      // A selecionada fica por cima das outras quando os pinos se encostam
      pinos.current.get(oficina.id)?.setIcon(pino(i + 1, ativo)).setZIndexOffset(ativo ? 1000 : 0);
    });
    const escolhida = selecionada ? pinos.current.get(selecionada) : undefined;
    if (escolhida) mapa.current?.panTo(escolhida.getLatLng());
  }, [oficinas, selecionada]);

  return <div ref={caixa} className="mapa" role="region" aria-label="Mapa das oficinas" />;
}
