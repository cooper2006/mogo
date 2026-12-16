<template>
  <div class="mg-page knowledge-page">
    <div class="body">
      <KnowledgeDirectoryTree :model-value="directoryId" :shared-active="view==='shared'" :org-active="view==='org'" :shared-unread-count="sharedUnreadCount" :items="directories" :root-count="rootCount" @update:model-value="selectDirectory" @select-shared="selectShared" @select-org="selectOrg" @create="createDirectory" @rename="renameDirectory" @move="showMoveDirectory" @remove="removeDirectory" />
      <main class="content" @dragover.prevent="dragActive=true" @dragleave.self="dragActive=false" @drop.prevent="pageDrop">
          <div class="breadcrumb">{{ currentBreadcrumb }}</div>
          <div class="toolbar"><n-input v-model:value="keyword" clearable :placeholder="t('knowledge.search_placeholder')" @keyup.enter="searchResources" @clear="searchResources"/><n-button secondary @click="loadAll"><template #icon><n-icon><RefreshOutline /></n-icon></template>{{ t('knowledge.refresh') }}</n-button><n-button v-if="view==='mine'" type="primary" @click="uploadOpen=true"><template #icon><n-icon><CloudUploadOutline /></n-icon></template>{{ t('knowledge.upload') }}</n-button></div>
          <div v-if="dragActive&&view==='mine'" class="drop-mask">{{ t('knowledge.drop_here') }}</div>
          <div ref="listScrollRef" class="list-scroll">
            <n-spin :show="loading">
              <div v-if="items.length" class="knowledge-list">
                <div class="list-head">
                  <span>{{ t('knowledge.name') }}</span><span>{{ t('knowledge.status') }}</span><span class="context-column">{{ t(view === 'mine' ? 'knowledge.directory_column' : view === 'org' ? 'knowledge.org_source' : 'knowledge.share_source') }}</span><span>{{ t('knowledge.updated_at') }}</span><span class="actions-column">{{ t('knowledge.actions') }}</span>
                </div>
                <article v-for="item in items" :key="item.id" class="knowledge-row" :class="{ revoked: item.accessStatus === 'revoked' || item.accessStatus === 'deleted' }" @click="open(item)">
                  <div class="knowledge-main">
                    <div class="knowledge-title">
                      <strong :title="item.name">{{ item.name }}</strong>
                      <n-tag v-if="view==='mine'&&item.share?.shared" size="tiny" type="info" :bordered="false" class="shared-tag" :title="t('knowledge.shared_count',{count:item.share.recipientCount})">{{ t('knowledge.shared') }}</n-tag>
                      <span
                        v-if="hasUnreadMarker(item)"
                        class="unread-comment-dot"
                        :title="unreadMarkerText(item)"
                        :aria-label="unreadMarkerText(item)"
                      ></span>
                    </div>
                    <span :title="item.description || t('knowledge.no_description')">{{ item.description || t('knowledge.no_description') }}</span>
                    <div v-if="item.tags.length" class="row-tags"><n-tag v-for="tag in item.tags" :key="tag" size="tiny" :bordered="false">{{ tag }}</n-tag></div>
                  </div>
                  <div><KnowledgeLearningStatus :status="item.status" :revoked="item.accessStatus==='revoked'" :deleted="item.accessStatus==='deleted'" :retryable="view==='mine'" :has-document="!!item.activeDocumentId" @retry="retryFromStatus(item)" /></div>
                  <div class="context-column context-text">
                    <template v-if="view === 'shared'">{{ item.grantedBy?.displayName || item.grantedBy?.username || t('knowledge.colleague') }} · {{ t(item.canReshare ? 'knowledge.can_reshare' : 'knowledge.cannot_reshare') }}</template>
                    <template v-else-if="view === 'org'">{{ item.orgSource }}</template>
                    <template v-else>{{ directoryName(item.directoryId) }}</template>
                  </div>
                  <time>{{ formatTime(item.updatedAt) }}</time>
                  <div class="row-actions" @click.stop>
                    <TableActionButtons :actions="rowActions(item)" />
                  </div>
                </article>
              </div>
              <EmptyState v-else-if="!loading" :title="t(view==='mine'?'knowledge.emptyTitleMine':view==='org'?'knowledge.emptyTitleOrg':'knowledge.emptyTitleShared')">
                <p>{{ t(view==='mine'?'knowledge.emptyReasonMine':view==='org'?'knowledge.emptyReasonOrg':'knowledge.emptyReasonShared') }}</p>
                <p>{{ t(view==='mine'?'knowledge.emptyActionMine':'knowledge.emptyActionBrowse') }}</p>
              </EmptyState>
            </n-spin>
            <!-- 延迟加载哨兵：滚到这里自动续拉；不支持 IntersectionObserver 时可点按钮 -->
            <div ref="sentinelRef" class="load-sentinel">
              <span v-if="loadingMore" class="mg-caption">{{ t('ui.loading') }}</span>
              <button v-else-if="hasMore" type="button" class="load-more-btn" @click="loadMore">{{ t('ui.load_more') }}</button>
            </div>
          </div>
          <div v-if="total>0" class="pagination">
            <span>{{ t('knowledge.total',{count:total}) }}</span>
            <span class="mg-caption">{{ hasMore ? t('knowledge.loaded_progress',{loaded:items.length,total}) : t('knowledge.loaded_all',{total}) }}</span>
          </div>
      </main>
    </div>
    <KnowledgeUploadDialog v-model:show="uploadOpen" :directory-id="directoryId" @uploaded="loadAll" />
    <input ref="reuploadPicker" type="file" hidden @change="submitReupload" />
    <KnowledgeDirectoryMoveDialog v-model:show="directoryMoveOpen" :item="movingDirectory" :directories="directories" @moved="loadAll" />
    <KnowledgeResourceMoveDialog v-model:show="resourceMoveOpen" :item="movingResource" :directories="directories" @moved="loadAll" />
    <KnowledgeDetail v-model:show="detailOpen" :item="selected" @changed="handleDetailChanged" />
  </div>
</template>
<script setup lang="ts">
import { computed, h, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { formatAppDateTime } from '../composables/appTimezone'
import { NButton, NIcon, NInput, NSpin, NTag, useDialog, useMessage } from 'naive-ui'
import CloudUploadOutline from '@vicons/ionicons5/es/CloudUploadOutline'
import MoveOutline from '@vicons/ionicons5/es/MoveOutline'
import RefreshOutline from '@vicons/ionicons5/es/RefreshOutline'
import TrashOutline from '@vicons/ionicons5/es/TrashOutline'
import { createKnowledgeDirectory, deleteKnowledgeDirectory, deletePersonalKnowledge, dismissDeletedPersonalKnowledge, fetchKnowledgeDirectories, fetchOrganizationKnowledge, fetchPersonalKnowledge, relearnPersonalKnowledge, replacePersonalKnowledge, updateKnowledgeDirectory, uploadPersonalKnowledge, type KnowledgeDirectory, type OrganizationKnowledge, type PersonalKnowledge } from '../api/personalKnowledge'
import { fetchKnowledgeSourcePreview } from '../api/knowledgeSources'
import { useStatusPolling } from '../composables/useStatusPolling'
import { t } from '../composables/i18n'
import EmptyState from '@mogo/shared-ui/components/EmptyState.vue'
import KnowledgeDirectoryTree from './knowledge/KnowledgeDirectoryTree.vue'
import KnowledgeDirectoryMoveDialog from './knowledge/KnowledgeDirectoryMoveDialog.vue'
import KnowledgeResourceMoveDialog from './knowledge/KnowledgeResourceMoveDialog.vue'
import KnowledgeUploadDialog from './knowledge/KnowledgeUploadDialog.vue'
import KnowledgeDetail from './knowledge/KnowledgeDetail.vue'
import TableActionButtons from '@mogo/shared-ui/components/TableActionButtons.vue'
import type { TableAction } from '../utils/tableActions'
import KnowledgeLearningStatus from './knowledge/KnowledgeLearningStatus.vue'
import { isKnowledgeProcessingStatus } from './knowledge/knowledgeStatus'
const props=defineProps<{sharedUnreadCount:number;unreadCount:number}>()
/** 知识列表按「滚动到底续拉」加载（卡片/行列表不做分页器），单批 20 行。 */
const PAGE_SIZE=20
const emit=defineEmits<{viewed:[]}>(),message=useMessage(),dialog=useDialog(),view=ref<'mine'|'shared'|'org'>('mine'),directoryId=ref<string>('all'),directories=ref<KnowledgeDirectory[]>([]),rootCount=ref(0),items=ref<Array<PersonalKnowledge&{orgSource?:string}>>([]),keyword=ref(''),pageSize=PAGE_SIZE,total=ref(0),loadedPages=ref(1),loading=ref(false),loadingMore=ref(false),listScrollRef=ref<HTMLElement|null>(null),sentinelRef=ref<HTMLElement|null>(null),uploadOpen=ref(false),directoryMoveOpen=ref(false),movingDirectory=ref<KnowledgeDirectory|null>(null),resourceMoveOpen=ref(false),movingResource=ref<PersonalKnowledge|null>(null),detailOpen=ref(false),selected=ref<PersonalKnowledge|null>(null),dragActive=ref(false),reuploadPicker=ref<HTMLInputElement|null>(null),reuploadTarget=ref<PersonalKnowledge|null>(null)
/** 已加载条数 < 服务端总数 → 还有下一页。 */
const hasMore=computed(()=>items.value.length<total.value)
const flatDirectories=computed(()=>{const out:Array<KnowledgeDirectory&{depth:number}>=[];const walk=(rows:KnowledgeDirectory[],depth=0)=>rows.forEach(row=>{out.push({...row,depth});walk(row.children||[],depth+1)});walk(directories.value);return out})
function directoryName(id:string){return id ? flatDirectories.value.find(row=>row.id===id)?.name || t('knowledge.directory') : t('knowledge.uncategorized')}
function isDeletedNotice(item:PersonalKnowledge){return view.value==='shared'&&item.accessStatus==='deleted'&&!item.seen}
function isNewShare(item:PersonalKnowledge){return view.value==='shared'&&item.accessStatus==='active'&&!item.seen}
function hasUnreadMarker(item:PersonalKnowledge){return isDeletedNotice(item)||isNewShare(item)||Boolean(item.feedback?.unreadCount)}
function unreadMarkerText(item:PersonalKnowledge){if(isDeletedNotice(item)&&item.feedback?.unreadCount)return t('knowledge.deleted_notice_with_feedback',{count:item.feedback.unreadCount});if(isDeletedNotice(item))return t('knowledge.deleted_notice');if(isNewShare(item)&&item.feedback?.unreadCount)return t('knowledge.new_share_feedback',{count:item.feedback.unreadCount});if(isNewShare(item))return t('knowledge.new_share');return t('knowledge.new_feedback',{count:item.feedback?.unreadCount||0})}
const currentBreadcrumb=computed(()=>{if(view.value==='org')return t('knowledge.organization');if(view.value==='shared')return t('knowledge.shared_with_me');if(directoryId.value==='all')return`${t('knowledge.mine')} / ${t('knowledge.all')}`;if(directoryId.value==='')return`${t('knowledge.mine')} / ${t('knowledge.uncategorized')}`;const path:string[]=[];const find=(rows:KnowledgeDirectory[]):boolean=>{for(const row of rows){path.push(row.name);if(row.id===directoryId.value||find(row.children||[]))return true;path.pop()}return false};find(directories.value);return`${t('knowledge.mine')} / ${path.join(' / ')||t('knowledge.directory')}`})
async function loadDirectories(){const data=await fetchKnowledgeDirectories();directories.value=data.items;rootCount.value=data.rootCount}
function refreshSelectedAfterLoad(){if(!selected.value)return;const refreshed=items.value.find(item=>item.id===selected.value?.id);if(refreshed)selected.value=refreshed}
function reportLoadError(error:any,silent:boolean){if(!silent)message.error(error?.response?.data?.detail||t('knowledge.load_failed'))}
function orgAsItem(row:OrganizationKnowledge):PersonalKnowledge&{orgSource?:string}{return{id:row.id,ownerUserId:'',directoryId:'',name:row.name,description:row.description,tags:row.tags||[],status:row.status,error:row.error,activeDocumentId:row.id,canReshare:false,accessStatus:'active',grantedByUserId:'',seen:true,sharedAt:'',createdAt:row.createdAt,updatedAt:row.updatedAt,orgSource:`${row.createdByName||t('knowledge.org_admin')} · ${(row.fileExt||'').toUpperCase()}`}}
/** 取指定页（个人 / 共享 / 组织三个视图统一成 {items,total}）。 */
async function fetchPage(targetPage:number){const data=view.value==='org'?await(async()=>{const org=await fetchOrganizationKnowledge(keyword.value,targetPage,pageSize);return{items:org.items.map(orgAsItem),total:org.total}})():await fetchPersonalKnowledge(view.value,directoryId.value,keyword.value,targetPage,pageSize);return data}
/** 重置并拉第一页：搜索 / 切目录 / 切视图 / 刷新 / 上传后都走这里。 */
async function loadResources(silent=false){if(!silent)loading.value=true;try{const data=await fetchPage(1);items.value=data.items;total.value=data.total;loadedPages.value=1;refreshSelectedAfterLoad();if(view.value==='shared')emit('viewed')}catch(error:any){reportLoadError(error,silent)}finally{if(!silent)loading.value=false}}
/** 静默刷新已加载的页（状态轮询 / 未读数变化 / 单条操作后），保持列表长度不变。 */
async function refreshLoaded(){const pages=Math.min(loadedPages.value,5);try{const results=await Promise.all(Array.from({length:pages},(_,index)=>fetchPage(index+1)));items.value=results.flatMap(result=>result.items);total.value=results[0]?.total??total.value;refreshSelectedAfterLoad()}catch{/* 静默刷新失败不打扰用户，等下次轮询 */}}
/** 续拉下一页并追加；滚动到底自动触发，也可点「加载更多」。 */
async function loadMore(){if(loading.value||loadingMore.value||!hasMore.value)return;loadingMore.value=true;const next=loadedPages.value+1;try{const data=await fetchPage(next);const seen=new Set(items.value.map(item=>item.id));items.value=items.value.concat(data.items.filter(item=>!seen.has(item.id)));total.value=data.total;loadedPages.value=next}catch(error:any){reportLoadError(error,false)}finally{loadingMore.value=false}}
async function loadAll(){await Promise.all([loadDirectories(),loadResources()])}
function searchResources(){void loadResources()}
function selectDirectory(id:string){view.value='mine';directoryId.value=id;void loadResources()}
function selectShared(){view.value='shared';void loadResources()}
function selectOrg(){view.value='org';void loadResources()}
function promptName(title:string,initial='',onOk:(name:string)=>void){const value=ref(initial);dialog.create({title,content:()=>h(NInput,{value:value.value,'onUpdate:value':(next:string)=>value.value=next,placeholder:t('knowledge.directory_name_placeholder')}),positiveText:t('knowledge.confirm'),negativeText:t('knowledge.cancel'),onPositiveClick:()=>{if(!value.value.trim())return false;onOk(value.value.trim())}})}
function createDirectory(parentId:string){promptName(t('knowledge.create_directory'),'',async name=>{await createKnowledgeDirectory(name,parentId);await loadDirectories()})}
function renameDirectory(item:KnowledgeDirectory){promptName(t('knowledge.rename_directory'),item.name,async name=>{await updateKnowledgeDirectory(item.id,name,item.parentId);await loadDirectories()})}
function showMoveDirectory(item:KnowledgeDirectory){movingDirectory.value=item;directoryMoveOpen.value=true}
function showMoveKnowledge(item:PersonalKnowledge){movingResource.value=item;resourceMoveOpen.value=true}
async function removeDirectory(item:KnowledgeDirectory){try{await deleteKnowledgeDirectory(item.id);if(directoryId.value===item.id)directoryId.value='all';await loadAll()}catch{message.error(t('knowledge.directory_not_empty'))}}
function open(item:PersonalKnowledge){if(view.value==='org'){void openOrgPreview(item.id);return}selected.value=item;detailOpen.value=true}
async function openOrgPreview(documentId:string){try{const blob=await fetchKnowledgeSourcePreview(documentId);const url=URL.createObjectURL(blob);window.open(url,'_blank','noopener,noreferrer');setTimeout(()=>URL.revokeObjectURL(url),60000)}catch{message.error(t('knowledge.org_preview_failed'))}}
async function handleDetailChanged(){await refreshLoaded();emit('viewed')}
// 操作列统一为浅灰药丸图标按钮（与 admin-web 表格标准一致）。
function rowActions(item: PersonalKnowledge): TableAction[] {
  if (view.value === 'shared' && item.accessStatus === 'deleted') {
    return [{ label: t('knowledge.dismiss_deleted'), icon: 'delete', tone: 'error', onClick: () => dismissDeleted(item) }]
  }
  if (view.value !== 'mine') return []
  const actions: TableAction[] = []
  if (item.status === 'failed' && !item.activeDocumentId) {
    actions.push({ label: t('knowledge.reupload'), icon: 'publish', tone: 'primary', onClick: () => startReupload(item) })
  }
  actions.push(
    { label: t('knowledge.move'), icon: 'move', onClick: () => showMoveKnowledge(item) },
    { label: t('knowledge.delete'), icon: 'delete', tone: 'error', onClick: () => remove(item) },
  )
  return actions
}
function retryFromStatus(item:PersonalKnowledge){if(view.value!=='mine'||item.status!=='failed'||!item.activeDocumentId)return;dialog.warning({title:t('knowledge.relearn_title'),content:t('knowledge.relearn_confirm',{name:item.name}),positiveText:t('knowledge.relearn'),negativeText:t('knowledge.cancel'),onPositiveClick:async()=>{try{await relearnPersonalKnowledge(item.id);message.success(t('knowledge.relearn_submitted'));await refreshLoaded()}catch(error:any){message.error(error?.response?.data?.detail||t('knowledge.relearn_failed'))}}})}
// 无文档版本无法 relearn（409）——走替换上传入口，选择新文件后重新学习。
function startReupload(item:PersonalKnowledge){if(view.value!=='mine'||item.status!=='failed'||item.activeDocumentId)return;reuploadTarget.value=item;reuploadPicker.value?.click()}
async function submitReupload(event:Event){const input=event.target as HTMLInputElement;const file=input.files?.[0];const target=reuploadTarget.value;input.value='';reuploadTarget.value=null;if(!file||!target)return;loading.value=true;try{await replacePersonalKnowledge(target.id,file);message.success(t('knowledge.reupload_submitted'));await loadAll()}catch(error:any){message.error(error?.response?.data?.detail||t('knowledge.reupload_failed'))}finally{loading.value=false}}
function remove(item:PersonalKnowledge){const recipients=item.share?.recipientCount||0;dialog.warning({title:t('knowledge.delete_title'),content:t(recipients?'knowledge.delete_shared_confirm':'knowledge.delete_confirm',{name:item.name,count:recipients}),positiveText:t('knowledge.delete'),negativeText:t('knowledge.cancel'),onPositiveClick:async()=>{await deletePersonalKnowledge(item.id);await refreshLoaded()}})}
function dismissDeleted(item:PersonalKnowledge){dialog.warning({title:t('knowledge.dismiss_deleted_title'),content:t('knowledge.dismiss_deleted_confirm',{name:item.name}),positiveText:t('knowledge.dismiss_deleted'),negativeText:t('knowledge.cancel'),onPositiveClick:async()=>{try{await dismissDeletedPersonalKnowledge(item.id);message.success(t('knowledge.dismiss_deleted_success'));await refreshLoaded();emit('viewed')}catch(error:any){message.error(error?.response?.data?.detail||t('knowledge.dismiss_deleted_failed'))}}})}
const MAX_UPLOAD_FILES = 50
async function pageDrop(event:DragEvent){dragActive.value=false;if(view.value!=='mine')return;const files=Array.from(event.dataTransfer?.files||[]);if(!files.length)return;if(files.length>MAX_UPLOAD_FILES){message.warning(t('knowledge.upload_too_many_files',{count:MAX_UPLOAD_FILES}));return}loading.value=true;try{const result=await uploadPersonalKnowledge(files,directoryId.value==='all'?'':directoryId.value);const failed=result.items.filter(item=>item.status==='failed').length;message[failed?'warning':'success'](failed?t('knowledge.upload_partial_failed',{count:failed}):t('knowledge.upload_submitted'));await loadAll()}catch{message.error(t('knowledge.upload_failed'))}finally{loading.value=false}}
function formatTime(value:string){return formatAppDateTime(value,'--')}
const hasProcessingKnowledge=computed(()=>items.value.some(item=>item.accessStatus!=='revoked'&&isKnowledgeProcessingStatus(item.status)))
useStatusPolling({enabled:hasProcessingKnowledge,refresh:()=>refreshLoaded()})
watch(()=>props.unreadCount,()=>{void refreshLoaded()})
/** 滚动到底自动续拉：以列表滚动区为 root，提前 240px 预取。 */
let observer:IntersectionObserver|null=null
function setupObserver(){observer?.disconnect();observer=null;const target=sentinelRef.value;if(!target||typeof IntersectionObserver==='undefined')return;observer=new IntersectionObserver(entries=>{if(entries.some(entry=>entry.isIntersecting))void loadMore()},{root:listScrollRef.value,rootMargin:'240px 0px'});observer.observe(target)}
watch(sentinelRef,setupObserver)
onMounted(()=>{void loadAll();setupObserver()})
onBeforeUnmount(()=>{observer?.disconnect();observer=null})
</script>
<style scoped>
.knowledge-page {
  box-sizing: border-box;
  height: 100%;
  max-height: 100%;
  min-height: 0;
  overflow: hidden;
}.body{display:flex;width:100%;height:100%;min-height:0;gap:12px;overflow:hidden}.content{position:relative;display:flex;min-width:0;min-height:0;flex:1;flex-direction:column;padding:18px;overflow:hidden;border: 1px solid var(--mg-border);border-radius: 14px;background: var(--mg-bg-surface);box-shadow: var(--mg-shadow-raised)}.breadcrumb,.toolbar,.pagination{flex:0 0 auto}.breadcrumb{margin-bottom:10px;color: var(--mg-text-3);font-size:12px}.toolbar{display:flex;gap:10px;margin-bottom:16px}.toolbar .n-input{flex:1}.list-scroll{min-height:0;flex:1;overflow:auto;padding-right:4px;scrollbar-gutter:stable}.list-scroll :deep(.n-spin-container),.list-scroll :deep(.n-spin-content){height:100%;min-height:100%}.empty-state{width:100%;height:100%;display:grid;place-items:center}.pagination{display:flex;align-items:center;justify-content:space-between;padding-top:14px;color: var(--mg-text-3);font-size:12px}.knowledge-list{width:max(100%,1422px);overflow:visible;border: 1px solid var(--mg-border);border-radius:10px}.list-head,.knowledge-row{display:grid;grid-template-columns:548px 190px 180px 200px minmax(238px,1fr);gap:16px;align-items:center;padding:0}.list-head{min-height:40px;background: var(--mg-bg-subtle);color: var(--mg-text-3);font-size:12px;font-weight:600}.list-head>span:first-child{position:sticky;z-index:3;left:0;display:flex;height:100%;box-sizing:border-box;align-items:center;padding:0 14px;background: var(--mg-bg-subtle);box-shadow:var(--mg-shadow-sticky-right)}.knowledge-row{min-height:96px;border-top: 1px solid var(--mg-border);background: var(--mg-bg-surface);cursor:pointer;transition:background .15s ease}.knowledge-row:hover{background: var(--mg-bg-surface-hover)}.knowledge-row.revoked{opacity:.65}.knowledge-main{position:sticky;z-index:2;left:0;display:flex;height:100%;min-width:0;box-sizing:border-box;justify-content:center;flex-direction:column;gap:4px;padding:12px 14px;background: var(--mg-bg-surface);box-shadow:var(--mg-shadow-sticky-right);transition:background .15s ease}.knowledge-row:hover .knowledge-main{background: var(--mg-bg-surface-hover)}.knowledge-title{display:flex;min-width:0;align-items:center;gap:7px}.knowledge-title strong{min-width:0}.shared-tag{flex:0 0 auto}.unread-comment-dot{width:10px;height:10px;flex:0 0 10px;border-radius: 50%;background:var(--mg-danger-text)}.knowledge-main strong,.knowledge-main>span,.context-text{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.knowledge-main strong{color: var(--mg-text-1);font-size:14px}.knowledge-main>span,.context-text,.knowledge-row time{color: var(--mg-text-3);font-size:12px}.knowledge-row time{white-space:nowrap}.row-tags{display:flex;min-width:0;gap:4px;overflow:hidden}.row-actions{display:flex;min-width:max-content;justify-content:flex-end;gap:12px;padding-right:14px;white-space:nowrap}.actions-column{padding-right:14px;text-align:right}.drop-mask{position:absolute;z-index:3;inset:10px;display:grid;place-items:center;border: 2px dashed var(--mg-brand);border-radius: 12px;background: var(--mg-bg-glass);color: var(--mg-brand);font-size:18px;font-weight:700}
/* 延迟加载哨兵：滚到这里自动续拉，无 IntersectionObserver 时可点按钮 */
.load-sentinel{display:flex;min-height:44px;align-items:center;justify-content:center;padding:8px 0}
.load-more-btn{padding:4px 14px;border: 1px solid var(--mg-border);border-radius: var(--mg-radius-sm);background: var(--mg-bg-surface);color: var(--mg-text-2);font-size:12px;cursor:pointer;transition:color .15s ease,background-color .15s ease,border-color .15s ease}
.load-more-btn:hover{border-color: var(--mg-brand-soft-border);background: var(--mg-brand-soft);color: var(--mg-brand-text)}
</style>
