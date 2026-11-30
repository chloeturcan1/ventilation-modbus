<!-- Voyants de la page « Tendances » : liaison, mode, ventilateurs, alarmes.
     msg.payload est l'état de l'automate envoyé par « Vers le tableau de bord ». -->
<template>
  <div class="voyants">
    <div class="ligne">
      <span :class="['led', s.connected ? 'vert' : 'rouge']"></span>
      <strong>Liaison automate :</strong>
      {{ s.connected ? "OK" : "PERDUE - automate injoignable" }}
    </div>

    <template v-if="s.connected">
      <div class="ligne">
        <span class="led bleu"></span>
        <strong>Mode :</strong> {{ s.summer ? "été" : "hiver" }}
        <span v-if="s.smoke_extraction" class="tag orange">DÉSENFUMAGE</span>
        <span v-if="s.emergency_lock" class="tag rouge">ARRÊT D'URGENCE</span>
      </div>

      <div class="titre">Ventilateurs</div>
      <div class="grille">
        <div v-for="(on, i) in s.fans" :key="'v' + i" class="ligne">
          <span :class="['led', s.fan_defects[i] ? 'rouge' : on ? 'vert' : 'gris']"></span>
          V{{ i + 1 }} {{ i === 3 ? "(insufflation)" : "(extraction)" }} :
          {{ s.fan_defects[i] ? "DÉFAUT" : on ? "marche" : "arrêt" }}
        </div>
      </div>

      <div class="titre">Alarmes</div>
      <div class="grille">
        <div v-for="a in s.alarms" :key="a.label" class="ligne">
          <span :class="['led', a.active ? 'rouge' : a.latched ? 'orange' : 'gris']"></span>
          {{ a.label }}
        </div>
      </div>
    </template>

    <div class="liens">
      <a href="/ihm/dashboard/ihm">← IHM complète</a>
      <a href="/" target="nodered-editeur">Éditeur Node-RED</a>
    </div>
  </div>
</template>

<script>
export default {
  computed: {
    // Tant que rien n'est reçu, on affiche « liaison perdue ».
    s() {
      return (this.msg && this.msg.payload) || { connected: false };
    },
  },
};
</script>

<style scoped>
.voyants { font-size: 14px; line-height: 1.5; }
.ligne { display: flex; align-items: center; gap: 8px; padding: 2px 0; }
.titre { margin-top: 10px; font-weight: 700; }
.grille { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); column-gap: 12px; }
.led { width: 12px; height: 12px; border-radius: 50%; flex: none; border: 1px solid rgba(0, 0, 0, 0.15); }
.vert { background: #16a34a; }
.rouge { background: #dc2626; }
.orange { background: #f59e0b; }
.bleu { background: #2563eb; }
.gris { background: #d1d5db; }
.tag { color: #fff; font-size: 12px; font-weight: 700; padding: 1px 8px; border-radius: 6px; }
.liens { margin-top: 12px; display: flex; gap: 16px; }
</style>
