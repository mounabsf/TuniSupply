import { ALERTES_ACTIVE, LIEES_ACTIVE } from "./anomaliesConfig.js";
import {
  AlertTriangle, Boxes, Brain, ClipboardList, Gauge, Map, MapPinned,
  PlusCircle, ShieldAlert, Truck, Warehouse, Bell,
  Package, Route, Search, UserCog, UserPlus, Users, Building2, Sparkles,
} from "lucide-react";

export const modules = [
  {
    key: "demandes",
    title: "Demandes d'allocation",
    short: "Demandes",
    owner: "Mouna",
    icon: ClipboardList,
    base: "/demandes",
    prefixes: ["/demandes", "/regroupement"],
    ready: true, // ← ton module est prêt
    roles: ["ADMIN", "COMMERCANT", "GROSSISTE"],
    description: "Les commerçants demandent leurs produits subventionnés.",
    tone: { bg: "bg-emerald-50", text: "text-emerald-600", grad: "from-emerald-500 to-teal-600" },
    actions: [
      { label: "Mes demandes", icon: ClipboardList, to: "/demandes", end: true },
      { label: "Nouvelle demande", icon: PlusCircle, to: "/demandes/nouvelle", roles: ["ADMIN", "COMMERCANT"] },
      { label: "Regroupement par zone", icon: MapPinned, to: "/regroupement", roles: ["ADMIN", "GROSSISTE"] },
      { label: "Affecter les stocks", icon: Boxes, to: "/affectation-stock", roles: ["ADMIN", "GROSSISTE"] },
    ],
  },
    {
    key: "stocks",
    title: "Stocks des commerces",
    short: "Stocks",
    owner: "Yessin",
    icon: Boxes,
    base: "/stocks",
prefixes: ["/stocks", "/stock"],
ready: true,
roles: ["ADMIN", "COMMERCANT", "INSPECTEUR"],
description: "Suivi et contrôle des inventaires des Hanouts.",
tone: { bg: "bg-sky-50", text: "text-sky-600", grad: "from-sky-500 to-blue-600" },
actions: [
  { label: "Stocks", icon: Boxes, to: "/stocks", end: true },
  { label: "Déclarer un stock", icon: Package, to: "/stocks/nouveau", roles: ["ADMIN", "COMMERCANT"] },
  { label: "Produits en stock", icon: Boxes, to: "/stock", end: true, roles: ["ADMIN"] },
  { label: "Nouveau produit", icon: PlusCircle, to: "/stock/nouveau", roles: ["ADMIN"] },
  { label: "Historique", icon: ClipboardList, to: "/stock/historique", roles: ["ADMIN"] },
],
  },
  {
    key: "anomalies",
    title: "Anomalies & alertes",
    short: "Anomalies",
    owner: "Roua",
    icon: AlertTriangle,
    base: "/anomalies",
    prefixes: ["/anomalies"],
    ready: true,
    roles: ["ADMIN", "INSPECTEUR", "COMMERCANT"],
    description: "Signalements de prix abusifs et de spéculation.",
    tone: { bg: "bg-amber-50", text: "text-amber-600", grad: "from-amber-500 to-orange-600" },
    actions: [
      { label: "Anomalies signalées", icon: AlertTriangle, to: "/anomalies", end: true },
      { label: "Nouveau signalement", icon: PlusCircle, to: "/anomalies/nouveau" },
      { label: "Alertes prioritaires", icon: Bell, to: ALERTES_ACTIVE ? "/anomalies/alertes" : undefined, note: "sprint suivant", roles: ["ADMIN", "INSPECTEUR"] },
      // sans « to », le menu l'affiche grisé et non cliquable (voir LIEES_ACTIVE dans anomaliesConfig.js)
      { label: "Anomalies liées", icon: Search, to: LIEES_ACTIVE ? "/anomalies/liees" : undefined, note: "sprint suivant", roles: ["ADMIN", "INSPECTEUR"] },
    ],
  },
  {
    key: "ressources",
    title: "Centres de distribution",
    short: "Ressources",
    owner: "Oumaima",
    icon: Warehouse,
    base: "/ressources",
    prefixes: ["/ressources"],
    ready: true, // ← module d'Oumaima prêt (CRUD)
    roles: ["ADMIN", "LOGISTICIEN", "COMMERCANT"],
    description: "Réserves stratégiques des dépôts régionaux.",
    tone: { bg: "bg-violet-50", text: "text-violet-600", grad: "from-violet-500 to-purple-600" },
    actions: [
      { label: "Ajouter un lot", icon: PlusCircle, to: "/ressources/nouveau", roles: ["ADMIN", "LOGISTICIEN"] },
      { label: "Ressources en temps réel", icon: Warehouse, to: "/ressources", end: true },
      { label: "Seuils de pénurie", icon: Gauge, to: "/ressources/seuils", roles: ["ADMIN", "LOGISTICIEN"] },
      { label: "Alertes de pénurie", icon: Bell, to: "/ressources/alertes", roles: ["ADMIN", "LOGISTICIEN"] },
      { label: "Incohérences de volume", icon: ShieldAlert, to: "/ressources/incoherences", roles: ["ADMIN", "LOGISTICIEN"] },
    ],
  },
  {
    key: "logistique",
    title: "Opérations logistiques",
    short: "Logistique",
    owner: "Firas",
    icon: Truck,
    base: "/logistique",
    prefixes: ["/logistique"],
    ready: true,
    roles: ["ADMIN", "LOGISTICIEN"],
    description: "Tournées de livraison et risques de transport.",
    tone: { bg: "bg-rose-50", text: "text-rose-600", grad: "from-rose-500 to-pink-600" },
    actions: [
      { label: "Planifier une opération", icon: Route, to: "/logistique/nouvelle" },
      { label: "Consulter les opérations", icon: Truck, to: "/logistique", end: true },
      { label: "Niveau de risque d'une zone", icon: Gauge },
    ],
  },
  {
    key: "fournisseurs",
    title: "Fournisseurs",
    short: "Fournisseurs",
    owner: "Tout le groupe",
    icon: Building2,
    base: "/fournisseurs",
    prefixes: ["/fournisseurs"],
    ready: true,
    roles: ["ADMIN", "LOGISTICIEN"],
    description: "Suivi des fournisseurs, de leur fiabilité et de leurs livraisons.",
    tone: { bg: "bg-sky-50", text: "text-sky-600", grad: "from-sky-500 to-blue-600" },
    actions: [
      { label: "Liste des fournisseurs", icon: Building2, to: "/fournisseurs", end: true },
      { label: "Ajouter un fournisseur", icon: UserPlus, to: "/fournisseurs/nouveau", roles: ["ADMIN", "LOGISTICIEN"] },
      { label: "Trouver un grossiste", icon: Sparkles, to: "/fournisseurs/matching", roles: ["ADMIN", "LOGISTICIEN"] },
    ],
  },
   {
    key: "intelligence",
    title: "Carte & Intelligence IA",
    short: "Carte & IA",
    owner: "Tout le groupe",
    icon: Brain,
    base: "/intelligence",
    prefixes: ["/intelligence"],
    ready: true,
    // Rôles de l'API /api/ia/ (voir ia/permissions.py) : le commerçant n'y a pas accès
    roles: ["ADMIN", "INSPECTEUR", "GROSSISTE", "LOGISTICIEN"],
    description: "Analyses assistées par Gemini : comportements suspects et risque de pénurie.",
    tone: { bg: "bg-teal-50", text: "text-teal-600", grad: "from-teal-500 to-cyan-600" },
    actions: [
      { label: "Centre d'analyse IA", icon: Brain, to: "/intelligence", end: true, roles: ["ADMIN", "INSPECTEUR", "GROSSISTE"] },
      { label: "Comportements suspects", icon: ShieldAlert, to: "/intelligence/comportements", roles: ["ADMIN", "INSPECTEUR"] },
      { label: "Risque de pénurie", icon: Map, to: "/intelligence/penurie" },
    ],
  },
  {
    key: "comptes",
    title: "Gestion des comptes",
    short: "Comptes",
    owner: "Tout le groupe",
    icon: UserCog,
    base: "/comptes",
    prefixes: ["/comptes"],
    ready: true,
    adminOnly: true, // visible et accessible aux administrateurs uniquement
    description: "Création, modification et suppression des comptes utilisateurs.",
    tone: { bg: "bg-slate-100", text: "text-slate-700", grad: "from-slate-600 to-slate-800" },
    actions: [
      { label: "Tous les comptes", icon: Users, to: "/comptes", end: true },
      { label: "Nouveau compte", icon: UserPlus, to: "/comptes/nouveau" },
    ],
  },
];

// Modules affichés dans les menus : « adminOnly » est réservé au rôle ADMIN.
export const visibleModules = (user) =>
  modules.filter((m) => (!m.adminOnly || user?.role === "ADMIN")
    && (!m.roles || m.roles.includes(user?.role)));

export const isModuleActive = (m, pathname) =>
  m.prefixes.some((p) => pathname === p || pathname.startsWith(p + "/"));
