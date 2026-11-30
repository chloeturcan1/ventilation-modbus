// Prépare les widgets de la page « Tendances » du tableau de bord (Dashboard 2.0).
// Reçoit l'état de l'automate chaque seconde, depuis « Surveillance de la liaison ».
// Sorties : 1 jauge T_int, 2 jauge T_ext, 3 courbe de tendance, 4 voyants.
const s = msg.payload;
const leds = { payload: s };
if (!s.connected) {
    // Liaison perdue : jauges et courbe gardent leur dernière valeur, les voyants le signalent.
    node.status({ fill: "red", shape: "ring", text: "automate injoignable" });
    return [null, null, null, leds];
}
const chart = [
    { topic: "T_int (°C)", payload: s.t_int },
    { topic: "T_ext (°C)", payload: s.t_ext },
];
node.status({ fill: "green", shape: "dot", text: `T_int ${s.t_int.toFixed(1)} °C` });
return [{ payload: s.t_int }, { payload: s.t_ext }, chart, leds];
