// Écran de l'analyste. Ce fichier affiche ce que le serveur envoie et lui transmet les clics.
// Aucune règle de décision ici : l'état, le verrou et sa raison viennent du serveur (server.py et view.py).
// Tout texte passe par textContent : un texte hostile reste du texte, il ne devient jamais du HTML.
"use strict";

const $ = (selecteur) => document.querySelector(selecteur);
const SVG = "http://www.w3.org/2000/svg";
// [question posée, texte court du bouton quand la conversation a commencé]
const SUGGESTIONS = [["Pourquoi ce cas est-il à ce rang ?", "Ce rang ?"], ["Ai-je déjà vu un cas pareil ?", "Déjà vu ?"],
  ["Qu'est-ce qui manque pour être sûr ?", "Que manque-t-il ?"]];

let etat = null;            // ce que GET /api/etat a donné : cas arrivés, filtres, bandeaux
let cas = null;             // le cas ouvert, en entier
let ouvert = "";            // son numéro, par exemple « cas_47 »
let voulu = "";             // le dernier cas demandé, parfois encore en chargement
let filtre = "Tous";
let adresses = false;       // vraies adresses affichées ?
let enAttente = null;       // question envoyée, réponse pas encore arrivée
let echanges = [];
let lecture = 0;            // minuterie du rejeu (0 = en pause)
let enRejeu = false;
let suivre = false;         // pendant le rejeu, ouvrir tout seul les attaques qui arrivent
let dejaVus = new Set();    // barres déjà dessinées, pour animer seulement les nouvelles
const brouillons = {};      // commentaires commencés mais pas encore enregistrés

// ---------- Petits outils ----------
// Crée une balise. Les enfants sont du texte ou d'autres balises, jamais du HTML.
function balise(nom, attributs, ...enfants) {
  const noeud = document.createElement(nom);
  for (const [cle, valeur] of Object.entries(attributs || {})) {
    if (cle === "onclick" || cle === "oninput") noeud[cle] = valeur;
    else if (valeur === true) noeud.setAttribute(cle, "");
    else if (valeur !== false && valeur !== null) noeud.setAttribute(cle, valeur);
  }
  noeud.append(...enfants.filter((enfant) => enfant !== null));
  return noeud;
}

function dessin(nom, attributs, texte) {
  const noeud = document.createElementNS(SVG, nom);
  for (const [cle, valeur] of Object.entries(attributs)) noeud.setAttribute(cle, valeur);
  if (texte !== undefined) noeud.textContent = texte;
  return noeud;
}

// « cas_08 » -> « cas 8 », « machine_07 » -> « machine 07 »
function joli(texte) {
  return texte.replace(/\bcas_0?(\d+)/g, "cas\u00a0$1").replace(/machine_(\d+)/g, "machine\u00a0$1").replace(/fausse_alerte/g, "fausse alerte")
    .replace(/« /g, "«\u00a0").replace(/ ([»?!:;%])/g, "\u00a0$1");   // pas de retour à la ligne avant ces signes
}

// Texte avec les nombres en gras, comme une suite de morceaux
function avecNombres(texte) {
  const morceaux = joli(texte).split(/((?<=^|[ (])\d+(?:,\d+)?(?=[\s,.)%;:]|$))/);
  return morceaux.map((morceau, i) => (i % 2 === 1 ? balise("b", {}, morceau) : morceau));
}

const nombre = (valeur) => valeur.toLocaleString("fr-FR");
const pluriel = (n, mot) => nombre(n) + " " + mot + (n > 1 ? "s" : "");

// Demande au serveur. Une erreur devient un message lisible, avec son code.
async function demander(chemin, corps) {
  const options = corps === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps) };
  let reponse;
  try {
    reponse = await fetch(chemin + (adresses ? "?adresses=true" : ""), options);
  } catch {
    throw { code: 0, message: "Le serveur ne répond pas. Relancez-le, puis rechargez la page." };
  }
  const donnees = await reponse.json().catch(() => ({ message: "Réponse illisible du serveur." }));
  if (!reponse.ok) throw { code: reponse.status, message: donnees.message };
  return donnees;
}

let finMessage = 0;
function annoncer(texte, erreur) {
  const zone = $("#message");
  zone.textContent = joli(texte);
  zone.className = "bandeau" + (erreur ? " alerte" : "");
  zone.hidden = false;
  clearTimeout(finMessage);
  finMessage = setTimeout(() => { zone.hidden = true; }, erreur ? 9000 : 3000);
}

// ---------- Haut de page ----------
const ICONES = { lire: "M1 0l9 5-9 5z", pause: "M1 0h3v10H1zM6 0h3v10H6z" };

function dessinerHaut() {
  $("#etat").textContent = pluriel(etat.nb_arrives, "incident") + ", " + etat.dernier;
  const bouton = $("#play");
  const image = dessin("svg", { viewBox: "0 0 10 10", "aria-hidden": "true" });
  image.append(dessin("path", { d: lecture ? ICONES.pause : ICONES.lire }));
  bouton.replaceChildren(image, lecture ? "Pause" : enRejeu ? "Reprendre" : "Rejouer les trois jours");
  $("#zone-vitesse").hidden = !enRejeu;
  $("#tout").hidden = !enRejeu;

  $("#demo").hidden = etat.journal_de_demo === "";
  $("#demo").textContent = "Journal de démonstration : " + etat.journal_de_demo + ". Ce ne sont pas vos vraies décisions.";
  $("#abime").hidden = etat.lignes_abimees === 0;
  $("#abime").textContent = pluriel(etat.lignes_abimees, "ligne") + " illisible(s) dans le journal des décisions, ignorée(s) mais pas effacée(s). Une décision peut manquer.";

  $("#filtres").replaceChildren(...etat.filtres.map((f) => balise("button",
    { type: "button", class: f.couleur, "aria-pressed": String(f.nom === filtre), onclick: () => { filtre = f.nom; dessinerListes(); } },
    f.couleur ? balise("i", {}) : null, f.texte + " " + f.nombre)));
}

// ---------- Frise : la hauteur d'une barre est la priorité ----------
let barres = [];   // [position, numéro], pour savoir quelle barre est sous la souris

function dessinerFrise() {
  const zone = $("#temps"), largeur = zone.clientWidth, hauteur = zone.clientHeight;
  if (!largeur) return;
  const { jours, heure_min: debut, heure_max: fin } = etat.frise;
  const espace = 22, large = (largeur - espace * (jours.length - 1)) / jours.length, sol = hauteur - 22;
  const dessins = [];
  barres = [];
  jours.forEach((jour, i) => {
    const x = i * (large + espace);
    dessins.push(dessin("line", { x1: x, x2: x + large, y1: sol, y2: sol }));
    dessins.push(dessin("text", { x: x, y: hauteur - 5 }, large > 150 ? jour.nom + ", " + debut + " h" : jour.nom));
    if (large > 150) dessins.push(dessin("text", { x: x + large, y: hauteur - 5, "text-anchor": "end" }, fin + " h"));
  });
  for (const c of etat.cas) {
    const [h, m, s] = c.heure.split(":").map(Number);
    const jour = jours.findIndex((j) => j.date === c.date);
    const x = jour * (large + espace) + ((h + m / 60 + s / 3600 - debut) / (fin - debut)) * (large - 6);
    const haut = 8 + (hauteur - 38) * (1 - Math.log(c.rang) / Math.log(200));   // échelle log : le rang va de 1 à 197
    const classes = [c.decision];
    if (!c.filtres.includes(filtre)) classes.push("pale");
    if (c.numero === ouvert) classes.push("ici");
    if (!dejaVus.has(c.numero)) classes.push("neuf");
    const barre = dessin("rect", { x: x, y: sol - haut, width: c.numero === ouvert ? 7 : 4, height: haut, rx: 2, class: classes.join(" ") });
    barre.append(dessin("title", {}, joli(c.numero) + ", " + c.decision_texte + ", rang " + c.rang));
    dessins.push(barre);
    if (c.filtres.includes(filtre)) barres.push([x + 2, c.numero]);
  }
  dejaVus = new Set(etat.cas.map((c) => c.numero));
  zone.replaceChildren(...dessins);
}

$("#temps").onclick = (e) => {
  const x = e.clientX - $("#temps").getBoundingClientRect().left;
  const proches = [...barres].sort((a, b) => Math.abs(a[0] - x) - Math.abs(b[0] - x));
  if (proches.length) choisir(proches[0][1]);
};

// ---------- Liste ----------
const montres = () => etat.cas.filter((c) => c.filtres.includes(filtre));   // déjà triés par le serveur

function marque(c) {
  if (c.panne) return balise("em", { class: "attention" }, "Panne");
  if (c.suspendue) return balise("em", { class: "attention" }, "Suspendue");
  return balise("em", {}, c.conclusion ? "Traité" : "");
}

function dessinerListe() {
  const zone = $("#liste"), position = zone.scrollTop, avaitFocus = zone.contains(document.activeElement);
  const boutons = montres().map((c) => balise("button",
    { type: "button", class: c.decision, "data-n": c.numero, "aria-current": String(c.numero === ouvert), onclick: () => choisir(c.numero) },
    balise("span", { class: "r" }, String(c.rang)),
    balise("span", {}, balise("b", {}, joli(c.numero).replace("cas", "Cas")),
      balise("small", {}, c.decision_texte + ", " + c.heure.slice(0, 5) + (c.technique ? ", " + c.technique : ""))),
    marque(c)));
  zone.replaceChildren(...(boutons.length ? boutons : [balise("p", { class: "vide" }, "Aucun cas ici pour le moment.")]));
  zone.scrollTop = position;
  if (avaitFocus) $("#liste [aria-current=true]")?.focus({ preventScroll: true });
}

function montrerDansListe() {
  const zone = $("#liste"), bouton = $("#liste [aria-current=true]");
  if (!bouton) return;
  const haut = bouton.offsetTop - zone.offsetTop;
  if (haut < zone.scrollTop || haut + bouton.offsetHeight > zone.scrollTop + zone.clientHeight) zone.scrollTop = haut - 60;
}

function dessinerListes() { dessinerHaut(); dessinerFrise(); dessinerListe(); }

// ---------- Carte des machines ----------
function dessinerMachine(x, y, nom, serveur) {
  const groupe = dessin("g", {});
  groupe.append(dessin("rect", { class: "m", x: x - 23, y: y - (serveur ? 28 : 20), width: 46, height: serveur ? 56 : 34, rx: 5 }));
  if (serveur) {
    for (const d of [-14, 0, 14]) {
      groupe.append(dessin("path", { class: "d", d: `M${x - 14} ${y + d}h18`, "stroke-width": 1.6 }), dessin("circle", { class: "voyant", cx: x + 13, cy: y + d, r: 2.2 }));
    }
  } else groupe.append(dessin("path", { class: "d", d: `M${x - 32} ${y + 20}h64`, "stroke-linecap": "round", "stroke-width": 3 }));
  groupe.append(dessin("text", { x: x, y: y + (serveur ? 48 : 44), "text-anchor": "middle" }, joli(nom)));
  return groupe;
}

function dessinerCarte() {
  const zone = $("#carte");
  if (!zone || !cas) return;
  const carte = cas.carte, cibles = carte.cibles, L = zone.clientWidth, H = zone.clientHeight;
  const seule = cibles.length === 1, petites = cibles.length > 2, etroit = L < 420;
  // Beaucoup de machines : des ronds, avec le nom à droite. La place dépend de la longueur du nom (adresse IP ou non)
  const plusLong = Math.max(...cibles.map((cible) => cible.nom.length));
  const x1 = 58, x2 = petites ? L - plusLong * 7.4 - 24 : L - 58, y1 = H / 2 - 8, dessins = [], etiquettes = [];
  zone.setAttribute("class", cibles.length > 4 ? "dense" : "");
  cibles.forEach((cible, i) => {
    const y = seule ? y1 : 28 + (i * (H - (etroit ? 86 : 56))) / (cibles.length - 1);
    // Plus de flux = plus de traits, mais sans échelle : la légende le dit. Nombre inconnu : un seul trait.
    let traits = 1;
    if (cible.nb_flux) traits = Math.min(seule ? 15 : 4, Math.max(1, Math.round(Math.log2(cible.nb_flux) * (seule ? 1.5 : 0.8))));
    for (let j = 0; j < traits; j++) {
      const d = (j - (traits - 1) / 2) * (seule ? 11 : 7);
      const chemin = `M${x1 + 34} ${y1 + d * 0.35}C${L * 0.36} ${y1 + d * 1.6} ${L * 0.64} ${y + d * 1.6} ${petites ? x2 - 10 : x2 - 26} ${y + d * 0.35}`;
      const point = dessin("path", { class: "f", d: chemin });
      point.style.animationDelay = -((j * 0.47 + i * 0.3) % 2.6) + "s";
      dessins.push(dessin("path", { class: "l", d: chemin }), point);
    }
    if (petites) {
      etiquettes.push(dessin("circle", { class: "m", cx: x2, cy: y, r: 7 }));
      etiquettes.push(dessin("text", { x: x2 + 14, y: y + 5 }, joli(cible.nom)));
    } else etiquettes.push(dessinerMachine(x2, y, cible.nom, true));
  });
  etiquettes.push(dessinerMachine(x1, y1, carte.source, false));

  let texte = nombre(carte.nb_flux) + " flux";
  if (carte.nb_machines > 1) texte += ", " + carte.nb_machines + " machines";
  texte += carte.nb_ports === 1 ? ", port " + carte.port_principal : ", " + carte.nb_ports + " ports";
  const large = texte.length * 7.6 + 26, y = etroit ? H - 18 : y1;
  etiquettes.push(dessin("rect", { class: "fond", x: L / 2 - large / 2, y: y - 17, width: large, height: 34, rx: 17 }));
  etiquettes.push(dessin("text", { x: L / 2, y: y + 5, "text-anchor": "middle" }, texte));
  zone.replaceChildren(...dessins, ...etiquettes);
}

function legendeCarte(carte) {
  let texte = "Dessin simplifié : un trait n'est pas un flux.";
  if (carte.non_dessinees > 0) texte += " " + pluriel(carte.non_dessinees, "machine") + (carte.non_dessinees > 1 ? " ne sont pas dessinées." : " n'est pas dessinée.");
  return texte + " Une machine garde le même nom dans tous les cas et chez l'assistant.";
}

// ---------- Décisions ----------
function champCommentaire(cle) {
  const nom = ouvert + "|" + cle;
  const champ = balise("input", { class: "commentaire", maxlength: "500", placeholder: "Commentaire, enregistré avec votre choix",
    "aria-label": "Commentaire facultatif", "data-commentaire": cle, oninput: (e) => { brouillons[nom] = e.target.value; } });
  champ.value = brouillons[nom] || "";
  champ.hidden = brouillons[nom] === undefined;
  const bouton = balise("button", { type: "button", class: "lien", onclick: () => {
    champ.hidden = false; bouton.hidden = true; brouillons[nom] = champ.value; champ.focus();
  } }, "Ajouter un commentaire");
  bouton.hidden = !champ.hidden;
  return [champ, bouton];
}

function boutonsChoix(genre, cle, boutons) {
  return balise("div", { class: "ch" }, ...boutons.map((b) => balise("button",
    { type: "button", class: { "approuvée": "oui", "pas encore faite": "neutre" }[b.valeur] || "", "data-choix": cle + "|" + b.valeur, "aria-pressed": String(b.choisi),
      disabled: b.verrouille, onclick: () => decider(genre, cle, b.valeur) }, b.texte)));
}

let decisionEnCours = false;
async function decider(genre, cle, choix) {
  if (decisionEnCours) return;
  decisionEnCours = true;
  suivre = false;
  const numero = ouvert, nom = numero + "|" + cle;
  try {
    const recu = await demander("/api/decisions", { cas: numero, genre: genre, cle: cle, choix: choix, commentaire: brouillons[nom] || "", version: cas.version });
    delete brouillons[nom];
    etat = await demander("/api/etat");
    if (ouvert === numero) { cas = recu; dessinerCas(); $(`[data-choix="${cle}|${choix}"]`)?.focus({ preventScroll: true }); }
    dessinerListes();
    annoncer("Noté pour " + numero + " : " + choix + ".");
  } catch (erreur) {
    annoncer(erreur.message, true);
    await rafraichir();
  } finally { decisionEnCours = false; }
}

function dessinerElement(e) {
  const verification = e.genre === "vérification";
  return balise("div", { class: "et" },
    balise("strong", {}, verification ? "Vérification " + e.cle : "Action " + e.cle + " : " + e.nom),
    e.effet ? balise("span", { class: "tag" }, e.effet) : null,
    balise("p", {}, joli(e.explication)),
    e.id || e.ajoutee_par_code ? balise("p", { class: "note" }, [e.id, e.ajoutee_par_code ? "Ajoutée par le code, pas par les agents." : ""].filter(Boolean).join(". ")) : null,
    e.suspendue ? balise("p", { class: "suspendue" }, "Approbation suspendue : les vérifications ou la conclusion ont changé depuis. Il faudra approuver de nouveau.") : null,
    boutonsChoix(e.genre, e.cle, e.boutons),
    e.verrou ? balise("p", { class: "pq" }, joli(e.verrou)) : null,
    ...champCommentaire(e.cle));
}

// ---------- Le cas ouvert ----------
function avisIA() {
  let texte = "Avis de l'IA, confiance " + cas.confiance + ". ";
  if (cas.technique_id) texte += "Technique " + cas.technique_id + ". ";
  if (cas.technique_incertaine) texte += "Technique incertaine. ";
  if (cas.rf === "inconnu") return texte + "Le Random Forest ne reconnaît aucune attaque connue.";
  return texte + "Le Random Forest propose " + cas.rf.replace(/_/g, " ") + " (" + cas.rf_part + " % des flux), non vérifié.";
}

function signal(titre, textes, classe) {
  if (!textes.length) return null;
  return balise("div", { class: "signal " + classe, role: "note" }, balise("strong", {}, titre), balise("ul", {}, ...textes.map((t) => balise("li", {}, joli(t)))));
}

function dessinerCas() {
  const verifications = cas.elements.filter((e) => e.genre === "vérification");
  const actions = cas.elements.filter((e) => e.genre === "action");
  const resumeOuvert = $("#resume")?.open && $("#cas").dataset.numero === cas.numero;
  const zone = $("#cas");
  zone.className = "cas " + cas.decision;
  zone.dataset.numero = cas.numero;

  const tete = balise("div", { class: "tete" },
    balise("p", {}, joli(cas.numero).replace("cas", "Cas") + ", rang " + cas.rang + ", " + cas.jour + " à " + cas.heure + " UTC"),
    balise("h1", {}, cas.decision_texte + (cas.technique ? " : " + cas.technique : "")),
    balise("p", {}, avisIA()));
  const carte = dessin("svg", { id: "carte", role: "img", "aria-label": nombre(cas.carte.nb_flux) + " flux de " + joli(cas.carte.source) + " vers " + pluriel(cas.carte.nb_machines, "machine") });
  tete.append(carte, balise("p", { class: "legende" }, legendeCarte(cas.carte)));

  const vu = balise("section", {}, balise("h2", {}, "Ce que l'IA a vu"),
    balise("ul", { class: "pr" }, ...cas.preuves.map((p) => balise("li", {}, ...avecNombres(p)))),
    balise("h3", {}, "Ce qui manque pour être sûr"), balise("p", { class: "soft" }, joli(cas.manque) || "Rien de signalé."),
    ...cas.notes.map((n) => balise("p", { class: "soft petit" }, "Note du code : " + joli(n))),
    balise("details", { id: "resume", open: Boolean(resumeOuvert) }, balise("summary", {}, "Lire le résumé complet"), balise("p", { class: "soft" }, joli(cas.resume))));

  const decider_ = balise("section", {}, balise("h2", {}, "À vous de décider"), balise("h3", {}, "Vérifications à faire"),
    ...(verifications.length ? verifications.map(dessinerElement) : [balise("p", { class: "soft" }, "Aucune vérification proposée.")]),
    balise("h3", {}, "Conclusion sur l'incident"),
    balise("div", { class: "et" }, boutonsChoix("conclusion", "", cas.conclusions),
      balise("p", { class: "note" }, "« Fausse alerte » suspend les approbations déjà données aux actions à confirmer."), ...champCommentaire("")));

  const blocActions = actions.length ? balise("section", { class: "act" }, balise("h2", {}, "Actions proposées"),
    balise("p", { class: "soft petit" }, "Approuver note seulement votre accord. Rien n'est exécuté."),
    balise("div", { class: "grille" }, ...actions.map(dessinerElement))) : null;

  const lignes = cas.historique.map((h) => balise("li", {}, balise("time", {}, h.heure), h.quoi + " : " + h.choix + (h.commentaire ? " · « " + joli(h.commentaire) + " »" : "")));
  const historique = balise("section", { class: "act" }, balise("h2", {}, "Vos décisions sur ce cas"),
    lignes.length ? balise("ol", { class: "hist" }, ...lignes) : balise("p", { class: "soft petit" }, "Aucune décision enregistrée."));

  zone.replaceChildren(...[tete, signal("Panne pendant l'analyse : ce rapport est incomplet.", cas.pannes, "panne"),
    signal("Avertissement : à contrôler avant de décider.", cas.avertissements, ""),
    balise("div", { class: "deux" }, vu, decider_), blocActions, historique].filter(Boolean));
  dessinerCarte();
}

let demandeCas = 0;
async function ouvrir(numero) {
  const mienne = ++demandeCas;
  voulu = numero;
  const recu = await demander("/api/cas/" + numero);
  if (mienne !== demandeCas) return;   // un autre cas a été choisi entre-temps
  ouvert = numero;
  cas = recu;
  history.replaceState(null, "", "#" + numero);
  dessinerListes();
  montrerDansListe();
  dessinerCas();
  dessinerSuggestions();
}

// Choix fait par l'analyste : le rejeu continue, mais n'ouvre plus les cas tout seul
async function choisir(numero) {
  suivre = false;
  try { await ouvrir(numero); } catch (erreur) { annoncer(erreur.message, true); }
}

// Relit tout : après un refus, un changement d'affichage, ou un retour sur l'onglet
async function rafraichir() {
  try {
    etat = await demander("/api/etat");
    await ouvrir(etat.cas.some((c) => c.numero === voulu) ? voulu : etat.cas[0].numero);
    echanges = (await demander("/api/questions")).echanges;
    dessinerFil();
  } catch (erreur) { annoncer(erreur.message, true); }
}

// ---------- Rejeu ----------
function pause() { clearTimeout(lecture); lecture = 0; }

function programmer() { lecture = setTimeout(avancer, Number($("#vitesse").value)); }

async function avancer() {
  try {
    const recu = await demander("/api/rejeu", { action: "suivant" });
    if (!lecture) { etat = recu; dessinerListes(); return; }   // pause pendant la demande
    etat = recu;
    if (etat.fini) { pause(); enRejeu = false; } else programmer();
    const dernier = etat.cas.find((c) => c.numero === etat.dernier_cas);
    if (suivre && dernier.decision === "attaque") await ouvrir(dernier.numero);
    else dessinerListes();
  } catch (erreur) { pause(); dessinerHaut(); annoncer(erreur.message, true); }
}

$("#play").onclick = async () => {
  if (lecture) { pause(); dessinerHaut(); return; }
  try {
    if (!enRejeu) {
      etat = await demander("/api/rejeu", { action: "commencer" });
      enRejeu = true;
      suivre = true;
      filtre = "Tous";
      dejaVus = new Set();
      await ouvrir(etat.cas[0].numero);
      echanges = (await demander("/api/questions")).echanges;
      dessinerFil();
    }
    programmer();
    dessinerHaut();
  } catch (erreur) { annoncer(erreur.message, true); }
};

$("#tout").onclick = async () => {
  pause();
  try { etat = await demander("/api/rejeu", { action: "tout" }); enRejeu = false; await rafraichir(); } catch (erreur) { annoncer(erreur.message, true); }
};

// ---------- Assistant ----------
function dessinerReponse(r) {
  if (r.panne) return balise("div", { class: "rep" }, balise("p", { class: "avert" }, "Assistant indisponible : " + r.panne + " Le reste de l'écran marche normalement."));
  const bloc = balise("div", { class: "rep" });
  if (r.problemes.length) {   // toujours AVANT le texte
    bloc.append(balise("div", { class: "avert", role: "alert" }, balise("strong", {}, "Réponse à ne pas croire sans vérifier. Le contrôle automatique a trouvé :"),
      balise("ul", {}, ...r.problemes.map((p) => balise("li", {}, joli(p))))));
  }
  if (r.type === "je_ne_sais_pas") bloc.append(balise("p", { class: "rappel" }, "L'assistant ne sait pas répondre avec les données qu'il a."));
  bloc.append(balise("p", {}, ...avecNombres(r.texte)));
  if (r.type === "refus") bloc.append(balise("p", { class: "rappel" }, joli("L'assistant ne décide pas et n'agit pas. " + r.ou_cliquer)));
  for (const rappel of r.rappels) bloc.append(balise("p", { class: "rappel" }, "Rappel du code. " + joli(rappel)));
  bloc.append(balise("details", {}, balise("summary", {}, "Preuves, outils et coût"), balise("ul", {},
    ...r.preuves.map((p) => balise("li", {}, joli(p.cas + " · " + p.champ + " : " + p.valeur))),
    ...r.outils.map((o) => balise("li", {}, "Outil : " + joli(o))),
    balise("li", {}, "Coût : " + r.cout + " $, " + pluriel(r.appels, "appel") + " au LLM, " + r.secondes + " s"))));
  return bloc;
}

function dessinerQuestion(numero, question) {
  return [balise("p", { class: "sur" }, numero ? "Sur le " + joli(numero) : "Sans cas ouvert"), balise("div", { class: "q" }, joli(question))];
}

function dessinerFil() {
  const zone = $("#fil"), noeuds = [];
  if (!echanges.length && !enAttente) {
    noeuds.push(balise("div", { class: "rep" }, "Je lis les données des cas arrivés et vos décisions passées. Je ne bloque rien, je ne décide rien, et je peux me tromper. Votre question part vers le LLM sans les adresses IP."));
  }
  for (const r of echanges) noeuds.push(...dessinerQuestion(r.cas, r.question), dessinerReponse(r));
  if (enAttente) noeuds.push(...dessinerQuestion(enAttente.cas, enAttente.question), balise("p", { class: "attente" }, "L'assistant cherche dans les cas"));
  zone.replaceChildren(...noeuds);
  // montre le début de la dernière question, pas la fin de sa réponse
  const derniere = [...zone.querySelectorAll(".sur")].pop();
  if (derniere) zone.scrollTop = derniere.offsetTop - zone.offsetTop;
}

function dessinerSuggestions() {
  const court = echanges.length > 0 || enAttente !== null;   // laisse plus de place aux réponses
  $("#sug").replaceChildren(...SUGGESTIONS.map(([q, bref]) => balise("button", { type: "button", title: q, disabled: enAttente !== null, onclick: () => poser(q) }, court ? bref : q)));
  $("#envoyer").disabled = enAttente !== null;
}

async function poser(question) {
  if (enAttente || !question.trim()) return;
  suivre = false;
  enAttente = { cas: ouvert, question: question.trim() };   // la question reste liée à ce cas, même si on en ouvre un autre
  $("#question").value = "";
  dessinerFil();
  dessinerSuggestions();
  try {
    const avant = echanges.length;
    const recu = await demander("/api/questions", { question: enAttente.question, cas: enAttente.cas });
    echanges = recu.echanges;
    if (!recu.question_gardee) annoncer("La question n'a pas pu être gardée dans le journal des questions.", true);
    if (avant === 0 && echanges.length === 0) annoncer("Le rejeu est revenu en arrière : la réponse n'est pas montrée.", true);
  } catch (erreur) {
    annoncer(erreur.message, true);
    $("#question").value = question;
  }
  enAttente = null;
  dessinerFil();
  dessinerSuggestions();
}

$("#form").onsubmit = (e) => { e.preventDefault(); poser($("#question").value); };

// ---------- Réglages et clavier ----------
function mettreLook(nuit) {
  document.documentElement.dataset.look = nuit ? "nuit" : "";
  $("#look").textContent = nuit ? "Mode jour" : "Mode nuit";
}

$("#look").onclick = () => {
  const nuit = document.documentElement.dataset.look !== "nuit";
  mettreLook(nuit);
  try { localStorage.setItem("look", nuit ? "nuit" : "jour"); } catch { /* navigation privée : le choix n'est pas gardé */ }
};

$("#adresses").onclick = async () => {
  adresses = !adresses;
  $("#adresses").setAttribute("aria-pressed", String(adresses));
  $("#adresses").textContent = adresses ? "Masquer les adresses" : "Afficher les adresses";
  await rafraichir();
};

document.addEventListener("keydown", (e) => {
  if (!etat || e.ctrlKey || e.altKey || e.metaKey || e.target.closest?.("input, select, textarea")) return;
  const dansListe = $("#liste").contains(document.activeElement);
  let pas = 0;
  if (e.key === "j" || e.key === "J" || e.key === "ArrowRight" || (dansListe && e.key === "ArrowDown")) pas = 1;
  if (e.key === "k" || e.key === "K" || e.key === "ArrowLeft" || (dansListe && e.key === "ArrowUp")) pas = -1;
  if (!pas) return;
  const numeros = montres().map((c) => c.numero);
  if (!numeros.length) return;
  e.preventDefault();
  const place = numeros.indexOf(voulu);   // touche maintenue : on part du dernier cas demandé
  choisir(numeros[place === -1 ? 0 : Math.min(numeros.length - 1, Math.max(0, place + pas))]);
});

// Un autre onglet, ou l'écran Streamlit, a pu changer le journal
document.addEventListener("visibilitychange", async () => {
  if (document.hidden || !etat || lecture || decisionEnCours) return;
  try {
    const version = cas.version, recu = await demander("/api/cas/" + ouvert);
    if (recu.version !== version) await rafraichir();
  } catch { /* le prochain clic donnera le message */ }
});

// Sur grand écran, la liste et l'assistant remplissent la hauteur visible : la zone de question ne sort jamais de l'écran
function ajusterHauteur() {
  const haut = Math.max(0, $("main").getBoundingClientRect().top);
  document.documentElement.style.setProperty("--visible", Math.max(360, window.innerHeight - haut - 28) + "px");
}
window.addEventListener("scroll", ajusterHauteur, { passive: true });

new ResizeObserver(() => { ajusterHauteur(); if (etat) { dessinerFrise(); dessinerCarte(); } }).observe(document.body);

// ---------- Démarrage ----------
async function demarrer() {
  let look = null;
  try { look = localStorage.getItem("look"); } catch { /* rien de gardé */ }
  mettreLook(look === "nuit");
  dessinerSuggestions();
  dessinerFil();
  try {
    etat = await demander("/api/etat");
    enRejeu = !etat.fini;   // page rechargée au milieu d'un rejeu : il est en pause, « Reprendre » le continue
    const demande = location.hash.slice(1);
    await ouvrir(etat.cas.some((c) => c.numero === demande) ? demande : etat.cas[0].numero);
    echanges = (await demander("/api/questions")).echanges;
    dessinerFil();
    dessinerSuggestions();
    ajusterHauteur();
  } catch (erreur) {
    $("#cas").replaceChildren(balise("p", { class: "vide" }, erreur.message));
  }
}
demarrer();
