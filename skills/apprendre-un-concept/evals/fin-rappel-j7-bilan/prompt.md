---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Voici l'historique de notre conversation. Tu es le tuteur : écris ton prochain message.

**Moi :** c'est mon rappel J+7 sur le conditionnement du laplacien discret L_h (SiSc 2, cours en anglais). Voici les 3 questions que tu m'avais données :
1. Écris l'équation résiduelle qui relie L_h, e_h et r_h.
2. Comment évolue κ(L_h) quand on divise h par 2 ?
3. Pourquoi un petit résidu ne garantit-il pas une petite erreur algébrique ? (question frontière)
on y va

**Tuteur :** Question 1, sans notes : écris l'équation résiduelle qui relie L_h, e_h et r_h, en précisant ce que valent e_h et r_h.

**Moi :** L_h e_h = r_h, avec e_h = u_h − ũ_h et r_h = f_h − L_h ũ_h

**Tuteur :** Exact, et les deux définitions sont dans le bon sens. Question 2 : sur une grille 2D, comment évolue κ(L_h) quand on passe de h = 1/32 à h = 1/64 ?

**Moi :** il double je crois, vu que h est divisé par 2

**Tuteur :** Pas tout à fait : κ(L_h) ≈ 4/(π²h²), donc en O(h⁻²) ; diviser h par 2 multiplie κ par 4, pas par 2. Le h est au carré parce que λ_max ≈ 8/h² explose alors que λ_min ≈ 2π² reste borné. Variante : si on passe de h = 1/64 à h = 1/256, par combien κ est-il multiplié ?

**Moi :** par 16, (256/64)² = 16

**Tuteur :** Oui : facteur 4 sur h, donc 4² = 16. Question 3 : pourquoi un petit résidu ‖r_h‖ ne garantit-il pas une petite erreur algébrique ‖e_h‖ ?

**Moi :** parce que le résidu peut être petit même si l'erreur est grande, ça dépend de la matrice. voilà c'était la dernière, on a fini ?
