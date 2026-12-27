"""Les 4 figures du rapport (chapitres 2 et 3).

Règles suivies :
- aucun modèle n'est réentraîné et aucun test n'est relu pour faire un choix ;
- figure 1 : plages horaires recalculées à partir des CSV étiquetés (seulement `timestamp` et `label`),
  avec la même méthode que le notebook 01 (quantiles 1 % et 99 % des minutes de chaque attaque) ;
- figures 2, 3 et 4 : chiffres déjà obtenus, recopiés des notebooks 03, 05 et 05b (voir JOURNAL.md,
  étapes 6, 10 et 11). Chaque tableau indique d'où viennent ses valeurs.

Style commun : 3 couleurs au plus, valeurs écrites sur les barres, pas de titre dans l'image
(le titre est dans la légende LaTeX), police de 11 points à la taille finale.

Utilisation (depuis la racine du dépôt) :
    python -m isocrates.ml.figures
Les PDF sont écrits dans rapport/report/figures/.
"""
import matplotlib
matplotlib.use("Agg")   # pas de fenêtre : on écrit seulement des fichiers
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from isocrates.ml.data import BENIGN, LABEL, ROOT, TS, load_day

OUT_DIR = ROOT / "rapport" / "report" / "figures"

# Couleurs du rapport
BLUE = "#2F6FE0"     # Random Forest, attaques connues
ORANGE = "#D9822B"   # autoencodeur ou MLP, attaques inconnues
GREY = "#5B6B85"     # combinaison des deux, ou neutre

# Largeur finale dans le rapport : 0,85 x 16 cm de texte = 13,6 cm = 5,35 pouces.
# La figure est dessinée à sa taille finale : 11 points ici = 11 points dans le PDF.
WIDTH = 5.35

DAY_NAMES = {"lun": "Lundi", "mar": "Mardi", "mer": "Mercredi", "jeu": "Jeudi", "ven": "Vendredi"}
TRAIN_DAYS = ["lun", "mar", "mer"]

# Nom court écrit sur la figure 1 (le préfixe dos_ ou webattack_ ne tient pas)
SHORT_NAMES = {
    "ftp_patator": "ftp_patator", "ssh_patator": "ssh_patator",
    "dos_slowloris": "slowloris", "dos_slowhttptest": "slowhttptest",
    "dos_hulk": "hulk", "dos_goldeneye": "goldeneye", "heartbleed": "heartbleed",
    "webattack_bruteforce": "bruteforce", "webattack_xss": "xss",
    "webattack_sql_injection": "sql_injection",
    "bot": "bot", "portscan": "portscan", "ddos": "ddos",
}

# Placement du nom de chaque attaque sur la figure 1, choisi à la main pour éviter
# les chevauchements : (au-dessus ou en dessous de la barre, alignement horizontal).
# "right" = le texte finit à la fin de la barre ; "left" = il commence au début.
LABEL_PLACES = {
    "ftp_patator": ("dessus", "center"), "ssh_patator": ("dessus", "center"),
    "dos_slowloris": ("dessus", "right"), "dos_slowhttptest": ("dessous", "right"),
    "dos_hulk": ("dessus", "left"), "dos_goldeneye": ("dessous", "left"),
    "heartbleed": ("dessus", "center"),
    "webattack_bruteforce": ("dessus", "left"), "webattack_xss": ("dessous", "right"),
    "webattack_sql_injection": ("dessous", "left"),
    "bot": ("dessus", "center"), "portscan": ("dessus", "right"), "ddos": ("dessus", "left"),
}


def french_number(value, decimals):
    """Écrit un nombre à la française : virgule décimale, espace fine pour les milliers."""
    text = f"{value:,.{decimals}f}"
    text = text.replace(",", " ").replace(".", ",")
    return text


def setup_style():
    """Réglages communs à toutes les figures."""
    plt.rcParams.update({
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,   # texte vectoriel et sélectionnable dans le PDF
    })


def to_local_hours(timestamps):
    """Timestamps (µs, UTC) -> heure locale du banc d'essai en heures décimales (ex. 9,5 = 9 h 30).
    Comme dans le notebook 01, on arrondit d'abord à la minute."""
    utc_time = pd.to_datetime(timestamps, unit="us", utc=True)
    minutes = utc_time.dt.tz_convert("America/Halifax").dt.floor("min")
    return minutes.dt.hour + minutes.dt.minute / 60


def attack_windows():
    """Plage horaire de chaque attaque (quantiles 1 % et 99 % de ses minutes, comme le notebook 01).
    La fin vaut la minute du quantile 99 % plus une minute, pour que la barre couvre cette minute."""
    rows = []
    for day in DAY_NAMES:
        flows = load_day(day, usecols=[TS, LABEL])
        attacks = flows[flows[LABEL] != BENIGN]
        for name in attacks[LABEL].astype(str).unique():
            hours = to_local_hours(attacks.loc[attacks[LABEL] == name, TS])
            rows.append({
                "jour": day,
                "attaque": name,
                "début": hours.quantile(0.01, interpolation="lower"),
                "fin": hours.quantile(0.99, interpolation="lower") + 1 / 60,
            })
    return pd.DataFrame(rows)


def figure_chronologie(windows, path):
    """Figure 1 : diagramme de Gantt, une ligne par jour, un rectangle par attaque."""
    fig, ax = plt.subplots(figsize=(WIDTH, 4.6))
    days = list(DAY_NAMES)
    bar_height = 0.4
    row_gap = 1.6     # écart vertical entre deux jours, pour laisser la place aux noms

    for row_number, day in enumerate(days):
        y = (len(days) - 1 - row_number) * row_gap    # lundi en haut
        if day in TRAIN_DAYS:
            color = BLUE
        else:
            color = ORANGE
        day_attacks = windows[windows["jour"] == day]
        if len(day_attacks) == 0:
            ax.text(13, y, "aucune attaque", ha="center", va="center", color=GREY, style="italic")
        for _, attack in day_attacks.iterrows():
            start = attack["début"]
            end = attack["fin"]
            ax.barh(y, end - start, left=start, height=bar_height, color=color)

            place, align = LABEL_PLACES[attack["attaque"]]
            if align == "right":
                x = end
            elif align == "left":
                x = start
            else:
                x = (start + end) / 2
            if place == "dessus":
                ax.text(x, y + bar_height / 2 + 0.06, SHORT_NAMES[attack["attaque"]], ha=align, va="bottom")
            else:
                ax.text(x, y - bar_height / 2 - 0.06, SHORT_NAMES[attack["attaque"]], ha=align, va="top")

    ax.set_yticks([i * row_gap for i in range(len(days))])
    ax.set_yticklabels([DAY_NAMES[day] for day in reversed(days)])
    ax.set_ylim(-0.9, (len(days) - 1) * row_gap + 0.9)
    ax.set_xlim(9, 17)
    ax.set_xticks(range(9, 18))
    ax.set_xticklabels([f"{h} h" for h in range(9, 18)])
    ax.set_xlabel("heure locale du banc d'essai (UTC−3)")
    ax.grid(axis="x", color="#DDDDDD", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)

    legend_items = [Patch(color=BLUE, label="attaque connue (lun.–mer.)"),
                    Patch(color=ORANGE, label="attaque inconnue (jeu.–ven.)")]
    ax.legend(handles=legend_items, loc="upper center", bbox_to_anchor=(0.45, -0.16),
              ncol=2, frameon=False, handlelength=1.2, columnspacing=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def figure_f1_test_connu(path):
    """Figure 2 : F1 par classe sur le test connu, Random Forest contre MLP (heartbleed exclu).
    Valeurs : notebook 03, test_connu (JOURNAL.md, étape 6.5 ; rapport, tableau 3.3)."""
    classes = ["benign", "dos_goldeneye", "dos_hulk", "dos_slowhttptest",
               "dos_slowloris", "ftp_patator", "ssh_patator"]
    f1_rf = [0.999, 0.997, 0.997, 0.875, 0.862, 1.000, 0.972]
    f1_mlp = [1.000, 0.996, 0.997, 0.764, 0.786, 1.000, 0.991]

    fig, ax = plt.subplots(figsize=(WIDTH, 4.3))
    positions = np.arange(len(classes))[::-1]   # première classe en haut
    bar_height = 0.38
    axis_start = 0.7

    for i in range(len(classes)):
        y_rf = positions[i] + bar_height / 2
        y_mlp = positions[i] - bar_height / 2
        # les barres partent de 0,7 (début de l'axe) : on dessine donc la longueur au-delà de 0,7
        ax.barh(y_rf, f1_rf[i] - axis_start, left=axis_start, height=bar_height, color=BLUE)
        ax.barh(y_mlp, f1_mlp[i] - axis_start, left=axis_start, height=bar_height, color=ORANGE)
        # valeur écrite dans le bout de la barre, en blanc
        ax.text(f1_rf[i] - 0.004, y_rf, french_number(f1_rf[i], 3), ha="right", va="center", color="white")
        ax.text(f1_mlp[i] - 0.004, y_mlp, french_number(f1_mlp[i], 3), ha="right", va="center", color="white")

    ax.set_yticks(positions)
    ax.set_yticklabels(classes)
    ax.set_xlim(axis_start, 1.0)
    ticks = [0.7, 0.8, 0.9, 1.0]
    ax.set_xticks(ticks)
    ax.set_xticklabels([french_number(t, 1) for t in ticks])
    ax.set_xlabel("F1 sur le test connu")
    ax.tick_params(axis="y", length=0)
    legend_items = [Patch(color=BLUE, label="Random Forest"), Patch(color=ORANGE, label="MLP")]
    ax.legend(handles=legend_items, loc="upper center", bbox_to_anchor=(0.5, -0.14),
              ncol=2, frameon=False)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def figure_qui_voit_quoi(path):
    """Figure 3 : part des flux signalés sur le test inconnu par le Random Forest seul,
    l'autoencodeur seul et la combinaison des deux.
    Valeurs : notebook 05 (JOURNAL.md, étape 10.3 ; rapport, tableaux 3.5 et 3.8)."""
    attacks = ["portscan", "ddos", "bot", "bruteforce", "xss", "sql_injection"]
    rf = [0.03, 97.7, 0.0, 10.9, 11.3, 8.3]          # sql_injection : 1 flux sur 12
    autoencoder = [100.0, 100.0, 73.5, 5.4, 2.7, 0.0]
    combined = [100.0, 100.0, 73.5, 16.3, 14.1, 8.3]
    series = [("Random Forest", rf, BLUE), ("autoencodeur", autoencoder, ORANGE),
              ("combinaison des deux", combined, GREY)]

    fig, ax = plt.subplots(figsize=(WIDTH, 5.8))
    positions = np.arange(len(attacks))[::-1] * 1.25
    bar_height = 0.34

    for k in range(len(series)):
        label, values, color = series[k]
        offset = (1 - k) * bar_height      # Random Forest en haut, combinaison en bas
        for i in range(len(attacks)):
            y = positions[i] + offset
            ax.barh(y, values[i], height=bar_height, color=color)
            if values[i] == 0:
                text = "0 %"
            elif values[i] < 1:
                text = french_number(values[i], 2) + " %"
            elif values[i] == 100:
                text = "100 %"
            else:
                text = french_number(values[i], 1) + " %"
            ax.text(values[i] + 1.5, y, text, ha="left", va="center")

    ax.set_yticks(positions)
    ax.set_yticklabels(attacks)
    ax.set_xlim(0, 118)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("part des flux de l'attaque signalés (%)")
    ax.tick_params(axis="y", length=0)
    legend_items = [Patch(color=color, label=label) for label, _, color in series]
    ax.legend(handles=legend_items, loc="upper center", bbox_to_anchor=(0.45, -0.12),
              ncol=2, frameon=False, handlelength=1.2, columnspacing=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def figure_entonnoir(path):
    """Figure 4 : entonnoir du test inconnu, du flux à l'incident lu.
    Longueur de chaque barre = log10 du nombre, barres centrées pour la forme d'entonnoir.
    Valeurs : notebooks 02, 05 et 05b (JOURNAL.md, étapes 6.3, 10.4 et 11.4)."""
    stages = ["flux du test inconnu", "flux en alerte", "incidents",
              "incidents lus\n(priorisation)", "incidents\navec attaque"]
    counts = [655443, 262715, 487, 185, 13]

    fig, ax = plt.subplots(figsize=(WIDTH, 3.2))
    widest = np.log10(counts[0])
    for i in range(len(stages)):
        y = len(stages) - 1 - i
        width = np.log10(counts[i])
        left = (widest - width) / 2
        if i == len(stages) - 1:
            color = ORANGE    # la seule étape qui compte des attaques réelles
        else:
            color = GREY
        ax.barh(y, width, left=left, height=0.72, color=color)
        ax.text(widest / 2, y, french_number(counts[i], 0), ha="center", va="center",
                color="white", fontweight="bold")

    ax.set_yticks(range(len(stages)))
    ax.set_yticklabels(list(reversed(stages)))
    ax.set_xlim(0, widest)
    ax.set_xticks([])
    ax.tick_params(axis="y", length=0)
    for side in ["left", "bottom"]:
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def make_all(out_dir=OUT_DIR):
    """Produit les 4 figures en PDF vectoriel."""
    out_dir.mkdir(parents=True, exist_ok=True)
    setup_style()

    windows = attack_windows()
    print(windows.assign(début=windows["début"].round(3), fin=windows["fin"].round(3)).to_string(index=False))
    figure_chronologie(windows, out_dir / "fig1_chronologie_attaques.pdf")
    figure_f1_test_connu(out_dir / "fig2_f1_test_connu.pdf")
    figure_qui_voit_quoi(out_dir / "fig3_qui_voit_quoi.pdf")
    figure_entonnoir(out_dir / "fig4_entonnoir.pdf")
    print("Figures écrites dans", out_dir)


if __name__ == "__main__":
    make_all()
