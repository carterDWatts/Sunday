// Plan creation is now a validated agent/API operation, not an onboarding form.
async function saveProgram(page,plan){
 await page.evaluate(async plan=>{
  await request('/api/endurance/action',{account_id:data.account.id,action:'endurance_start',args:{
   request_id:crypto.randomUUID(),expected_state_revision:data.endurance.state.revision,plan:{...plan,expected_revision:0}}});
  data.endurance=await request('/api/endurance');render();
 },plan);
}
module.exports={saveProgram};
