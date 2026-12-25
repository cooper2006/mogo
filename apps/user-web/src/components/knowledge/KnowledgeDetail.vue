<template>
  <n-modal :show="show" preset="card" :title="knowledge?.name || t('knowledge.details')" class="detail-modal" style="width:min(1280px,calc(100vw - 32px))" @update:show="emit('update:show',$event)">
    <template #header-extra>
      <n-button v-if="knowledge?.canShare" type="primary" size="small" @click="shareOpen=true">{{ t('knowledge.share') }}</n-button>
    </template>
    <n-alert v-if="knowledge?.accessStatus === 'deleted'" type="warning" :title="t('knowledge.status_deleted')">{{ t('knowledge.source_deleted') }}</n-alert>
    <n-alert v-else-if="knowledge?.accessStatus === 'revoked'" type="warning" :title="t('knowledge.access_revoked')" />
    <div v-else-if="knowledge" class="detail-layout">
      <section class="preview-column">
        <div class="section-title"><strong>{{ t('knowledge.preview') }}</strong></div>
        <PersonalKnowledgePreview :document-id="knowledge.activeDocumentId" :title="knowledge.name" />
      </section>
      <aside class="detail-sidebar">
        <n-tabs v-model:value="tab" type="line" animated class="detail-tabs">
          <n-tab-pane name="discussion" :tab="t('knowledge.discussion')"><SkillFeedbackPanel resource-type="personal_knowledge" :resource-id="knowledge.id" :unread-count="item?.feedback?.unreadCount || 0" live @read="feedbackRead" /></n-tab-pane>
          <n-tab-pane name="metadata" :tab="t('knowledge.info')">
            <div class="knowledge-state-row">
              <span>{{ t('knowledge.learning_status') }}</span>
              <KnowledgeLearningStatus :status="knowledge.status" :retryable="canRetry" :has-document="!!knowledge.activeDocumentId" @retry="retryFromStatus" />
            </div>
            <n-alert v-if="knowledge.status==='failed' && knowledge.error" type="error" :show-icon="false" class="learning-error">{{ knowledge.error }}</n-alert>
            <KnowledgeMetadataForm v-if="knowledge.isOwner" :knowledge="knowledge" @saved="metadataSaved" />
            <div v-else class="metadata-readonly">
              <div><span>{{ t('knowledge.name') }}</span><strong>{{ knowledge.name }}</strong></div>
              <div><span>{{ t('knowledge.description') }}</span><strong>{{ knowledge.description || t('knowledge.no_description') }}</strong></div>
              <div><span>{{ t('knowledge.owner') }}</span><strong>{{ knowledge.owner?.displayName || knowledge.owner?.username || t('knowledge.colleague') }}</strong></div>
              <div><span>{{ t('knowledge.updated_at') }}</span><strong>{{ formatTime(knowledge.updatedAt) }}</strong></div>
            </div>
            <div v-if="knowledge.isOwner" class="file-actions">
              <div><strong>{{ t('knowledge.update_source') }}</strong><p>{{ t('knowledge.replace_hint') }}</p></div>
              <n-button secondary :loading="replacing" @click="replacePicker?.click()">{{ t('knowledge.replace_file') }}</n-button>
            </div>
          </n-tab-pane>
          <n-tab-pane v-if="knowledge.isOwner" name="permissions" :tab="t('knowledge.permissions')" class="permissions-pane">
            <div class="permission-head"><span>{{ t('knowledge.permissions_hint') }}</span><n-button type="primary" size="small" @click="shareOpen=true">{{ t('knowledge.add_share') }}</n-button></div>
            <n-spin :show="grantsLoading" class="grants-spin">
              <div v-if="grants.length" class="grants">
                <div v-for="grant in grants" :key="grant.userId">
                  <div><strong>{{ grant.user?.displayName || grant.user?.username || grant.userId }}</strong><small>{{ t('knowledge.shared_by_status',{name:grant.grantedBy?.displayName || grant.grantedBy?.username || grant.grantedByUserId,status:t(grant.status==='active'?'knowledge.active':'knowledge.revoked')}) }}</small></div>
                  <div v-if="grant.status==='active'" class="grant-actions"><n-switch :value="grant.canReshare" size="small" @update:value="value=>changeReshare(grant,value)"/><span>{{ t('knowledge.allow_reshare') }}</span><n-dropdown :options="revokeOptions" @select="(key:string)=>revoke(grant,key==='cascade')"><n-button size="small" type="error" secondary>{{ t('knowledge.revoke') }}</n-button></n-dropdown></div>
                </div>
              </div>
              <div v-else class="grants-empty"><n-empty :description="t('knowledge.no_grants')" /></div>
            </n-spin>
          </n-tab-pane>
        </n-tabs>
      </aside>
    </div>
    <KnowledgeShareDialog v-model:show="shareOpen" :knowledge="knowledge" @shared="shared" />
    <input ref="replacePicker" type="file" hidden @change="submitReplace" />
  </n-modal>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { formatAppDateTime } from '../../composables/appTimezone'
import { NAlert, NButton, NDropdown, NEmpty, NModal, NSpin, NSwitch, NTabPane, NTabs, useDialog, useMessage } from 'naive-ui'
import { fetchKnowledgeGrants, fetchPersonalKnowledgeItem, relearnPersonalKnowledge, replacePersonalKnowledge, revokePersonalKnowledge, updatePersonalKnowledgeGrant, type KnowledgeGrant, type PersonalKnowledge } from '../../api/personalKnowledge'
import { useStatusPolling } from '../../composables/useStatusPolling'
import { t } from '../../composables/i18n'
import SkillFeedbackPanel from '../skills/SkillFeedbackPanel.vue'
import KnowledgeLearningStatus from './KnowledgeLearningStatus.vue'
import KnowledgeMetadataForm from './KnowledgeMetadataForm.vue'
import KnowledgeShareDialog from './KnowledgeShareDialog.vue'
import PersonalKnowledgePreview from './PersonalKnowledgePreview.vue'
import { isKnowledgeProcessingStatus } from './knowledgeStatus'

const props=defineProps<{show:boolean;item:PersonalKnowledge|null}>()
const emit=defineEmits<{ 'update:show':[value:boolean]; changed:[] }>()
const message=useMessage(),dialog=useDialog(),knowledge=ref<PersonalKnowledge|null>(null),tab=ref('discussion'),grants=ref<KnowledgeGrant[]>([]),grantsLoading=ref(false),shareOpen=ref(false),replacePicker=ref<HTMLInputElement|null>(null),replacing=ref(false),shareSeenReported=ref(false)
const revokeOptions=computed(()=>[{label:t('knowledge.revoke_single'),key:'single'},{label:t('knowledge.revoke_cascade'),key:'cascade'}])
const canRetry=computed(()=>Boolean(knowledge.value?.isOwner&&knowledge.value.status==='failed'&&knowledge.value.activeDocumentId))
let loadSeq=0,grantsSeq=0

async function fetchCurrentKnowledge(item:PersonalKnowledge):Promise<PersonalKnowledge>{
  try{return await fetchPersonalKnowledgeItem(item.id)}catch(error:any){return error?.response?.status===403?{...item,accessStatus:'revoked'}:item}
}
async function load(includeGrants=true){
  const item=props.item
  if(!item)return
  const seq=++loadSeq
  const loaded=await fetchCurrentKnowledge(item)
  if(props.item?.id!==item.id||seq!==loadSeq)return
  knowledge.value=loaded
  if(!item.seen&&loaded.seen&&!shareSeenReported.value){shareSeenReported.value=true;emit('changed')}
  if(loaded.accessStatus==='revoked'||loaded.accessStatus==='deleted')return
  if(includeGrants&&loaded.isOwner)await loadGrants()
}
async function metadataSaved(){await load();emit('changed')}
function feedbackRead(){if(props.item?.feedback?.unreadCount)emit('changed')}
async function loadGrants(){
  const id=knowledge.value?.id
  if(!id||props.item?.id!==id)return
  const seq=++grantsSeq
  grantsLoading.value=true
  try{const items=(await fetchKnowledgeGrants(id)).items;if(props.item?.id===id&&seq===grantsSeq)grants.value=items}catch{message.error(t('knowledge.load_grants_failed'))}finally{if(seq===grantsSeq)grantsLoading.value=false}
}
async function shared(){await loadGrants();emit('changed')}
async function changeReshare(grant:KnowledgeGrant,value:boolean){if(!knowledge.value)return;try{await updatePersonalKnowledgeGrant(knowledge.value.id,grant.userId,value);grant.canReshare=value;message.success(t('knowledge.permission_updated'))}catch(error:any){message.error(error?.response?.data?.detail||t('knowledge.operation_failed'))}}
function revoke(grant:KnowledgeGrant,cascade=false){if(!knowledge.value)return;dialog.warning({title:t('knowledge.revoke'),content:t(cascade?'knowledge.revoke_cascade_hint':'knowledge.revoke_single_hint'),positiveText:t('knowledge.revoke'),negativeText:t('knowledge.back'),onPositiveClick:async()=>{await revokePersonalKnowledge(knowledge.value!.id,grant.userId,cascade);message.success(t('knowledge.permission_revoked'));await loadGrants();emit('changed')}})}
function retryFromStatus(){
  if(!canRetry.value||!knowledge.value)return
  dialog.warning({title:t('knowledge.relearn_title'),content:t('knowledge.relearn_detail_confirm'),positiveText:t('knowledge.relearn'),negativeText:t('knowledge.cancel'),onPositiveClick:async()=>{await relearnPersonalKnowledge(knowledge.value!.id);message.success(t('knowledge.relearn_submitted'));await load();emit('changed')}})
}
async function submitReplace(event:Event){
  const input=event.target as HTMLInputElement,file=input.files?.[0]
  if(!file||!knowledge.value)return
  replacing.value=true
  try{await replacePersonalKnowledge(knowledge.value.id,file);message.success(t('knowledge.replace_submitted'));await load();emit('changed')}catch(error:any){message.error(error?.response?.data?.detail||t('knowledge.replace_failed'))}finally{replacing.value=false;input.value=''}
}
function formatTime(value:string){return formatAppDateTime(value,'--')}
const isProcessing=computed(()=>Boolean(props.show&&knowledge.value&&isKnowledgeProcessingStatus(knowledge.value.status)))
useStatusPolling({enabled:isProcessing,refresh:()=>load(false)})
watch(()=>[props.show,props.item?.id],()=>{if(props.show){loadSeq++;grantsSeq++;knowledge.value=null;grants.value=[];tab.value='discussion';shareOpen.value=false;shareSeenReported.value=false;void load()}})
</script>

<style scoped>
.detail-layout{display:grid;height:min(720px,76vh);min-height:520px;grid-template-columns:minmax(0,1.55fr) minmax(380px,.85fr);gap:18px}.preview-column,.detail-sidebar{min-width:0;min-height:0}.preview-column{display:flex;flex-direction:column;gap:10px}.section-title{display:flex;align-items:baseline;justify-content:space-between}.detail-sidebar{display:flex;overflow:hidden;flex-direction:column}.knowledge-state-row{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px;padding-bottom:12px;border-bottom: 1px solid var(--mg-border);color: var(--mg-text-2);font-size:13px}.learning-error{margin:0 0 14px}.detail-tabs{min-height:0;flex:1}.detail-tabs :deep(.n-tabs-nav){padding:4px;border: 1px solid var(--mg-border);border-radius: 10px;background:var(--mg-bg-subtle)}.detail-tabs :deep(.n-tabs-nav--line-type){border-bottom:0}.detail-tabs :deep(.n-tabs-tab){flex:1;justify-content:center;padding:8px 12px;border-radius: 7px;color: var(--mg-text-2);font-weight:500;transition:color .2s ease,background-color .2s ease,box-shadow .2s ease}.detail-tabs :deep(.n-tabs-tab:hover){color:var(--mg-brand-text)}.detail-tabs :deep(.n-tabs-tab--active){color: var(--mg-brand);background: var(--mg-bg-surface);box-shadow:var(--mg-shadow-raised)}.detail-tabs :deep(.n-tabs-bar){display:none}.detail-tabs :deep(.n-tabs-pane-wrapper),.detail-tabs :deep(.n-tab-pane){height:100%;min-height:0}.detail-tabs :deep(.n-tab-pane){overflow:auto;padding-right:4px}.metadata-readonly{display:grid;gap:16px}.metadata-readonly>div{display:flex;flex-direction:column;gap:5px}.metadata-readonly span{color: var(--mg-text-3);font-size:12px}.file-actions{display:flex;align-items:center;justify-content:space-between;gap:18px;margin-top:22px;padding-top:18px;border-top:1px solid var(--mg-border-subtle)}.file-actions p{margin:5px 0 0;color: var(--mg-text-3);font-size:12px}.permission-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px;color: var(--mg-text-2);font-size:12px}.grants>div{display:flex;align-items:center;justify-content:space-between;padding:12px 0;border-bottom:1px solid var(--mg-border-subtle)}.grants small{display:block;margin-top:4px;color:var(--mg-text-3)}.grant-actions{display:flex;align-items:center;gap:8px;color: var(--mg-text-2);font-size:12px}@media(max-width:900px){.detail-layout{height:min(760px,80vh);grid-template-columns:1fr;grid-template-rows:minmax(260px,1fr) minmax(300px,1fr)}}

</style>
