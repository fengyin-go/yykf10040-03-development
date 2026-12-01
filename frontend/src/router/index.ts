import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import HandoverView from '@/views/HandoverView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 分区交接是竣工移交独立入口，必须排在动态模块路由之前。
    { path: '/completion/handover', name: 'handover', component: HandoverView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
