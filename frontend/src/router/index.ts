import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import SoilReviewView from '@/views/SoilReviewView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 测土配方不再用通用列表：/soil 直接进入筛选与采用页。
    { path: '/soil', name: 'soil-review', component: SoilReviewView },
    { path: '/soil-review', redirect: '/soil' },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
