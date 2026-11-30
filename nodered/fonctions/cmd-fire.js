// POST api/fire { detected } : déclenche ou coupe la détection incendie (désenfumage).
// Accessible sans connexion, comme un déclencheur manuel d'alarme incendie :
// il ne doit jamais être bloqué. Couper la détection n'arrête pas le
// désenfumage : le retour à la normale passe par l'acquittement.
const ihm = global.get("ihm");
const mm = ihm.mm;
try {
    const { detected } = msg.payload;
    if (typeof detected !== "boolean") throw new Error("'detected' doit etre true ou false");
    msg.user = ihm.currentUser(msg.req);
    // Noté pour le mail d'alerte, qui indique qui a déclenché le désenfumage.
    if (detected) ihm.lastFirePress = { user: msg.user ? msg.user.name : "non connecté", time: Date.now() };
    msg.writes = [{ fc: 5, address: mm.COIL_FIRE_DETECTION, quantity: 1, value: detected }];
    msg.actions = [detected ? "Détection incendie déclenchée" : "Détection incendie coupée"];
    return [msg, null];
} catch (err) {
    return [null, ihm.replyError(msg, err)];
}
