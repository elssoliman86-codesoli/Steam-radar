package com.steamradar.app

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.app.NotificationCompat
import androidx.work.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

data class Game(val id:Int,val name:String,val image:String,val price:String,val currency:String)
data class Region(val code:String,val name:String,val currency:String)
val regions=listOf(
 Region("us","United States","USD"),Region("eg","Egypt","EGP"),Region("ua","Ukraine","UAH"),Region("gb","United Kingdom","GBP"),Region("de","Germany","EUR"),Region("fr","France","EUR"),Region("tr","Türkiye","TRY"),Region("pl","Poland","PLN"),Region("in","India","INR"),Region("br","Brazil","BRL"),Region("ca","Canada","CAD"),Region("au","Australia","AUD"),Region("jp","Japan","JPY"),Region("sa","Saudi Arabia","SAR"),Region("ae","United Arab Emirates","AED"),Region("ar","Argentina","ARS"),Region("cl","Chile","CLP"),Region("co","Colombia","COP"),Region("hk","Hong Kong","HKD"),Region("id","Indonesia","IDR"),Region("il","Israel","ILS"),Region("kr","South Korea","KRW"),Region("kz","Kazakhstan","KZT"),Region("kw","Kuwait","KWD"),Region("my","Malaysia","MYR"),Region("mx","Mexico","MXN"),Region("nz","New Zealand","NZD"),Region("no","Norway","NOK"),Region("pe","Peru","PEN"),Region("ph","Philippines","PHP"),Region("qa","Qatar","QAR"),Region("rs","Serbia","RSD"),Region("sg","Singapore","SGD"),Region("za","South Africa","ZAR"),Region("ch","Switzerland","CHF"),Region("th","Thailand","THB"),Region("tw","Taiwan","TWD"),Region("vn","Vietnam","VND")
)
object Steam {
 private fun request(url:String):String {
  val c=URL(url).openConnection() as HttpURLConnection
  c.connectTimeout=12000;c.readTimeout=18000;c.setRequestProperty("User-Agent","Mozilla/5.0 SteamRadar Android")
  try { val code=c.responseCode;val body=(if(code in 200..299)c.inputStream else c.errorStream).bufferedReader().use{it.readText()};if(code !in 200..299) error("Steam HTTP "+code);return body } finally { c.disconnect() }
 }
 fun search(term:String,cc:String):List<Game>{
  val q=URLEncoder.encode(term,"UTF-8");val arr=JSONObject(request("https://store.steampowered.com/api/storesearch/?term="+q+"&cc="+cc+"&l=en")).optJSONArray("items")?:JSONArray()
  return (0 until arr.length()).mapNotNull { i -> val o=arr.optJSONObject(i)?:return@mapNotNull null;val id=o.optInt("id");if(id<1)null else Game(id,o.optString("name"),o.optString("tiny_image"),o.optJSONObject("price")?.optString("final_formatted")?:"See price",o.optJSONObject("price")?.optString("currency")?:"") }
 }
 fun top(cc:String):List<Game>{
  val root=JSONObject(request("https://store.steampowered.com/api/featuredcategories/?cc="+cc+"&l=en"));val arr=(root.optJSONObject("top_sellers")?:root.optJSONObject("top-sellers")?:JSONObject()).optJSONArray("items")?:JSONArray()
  return (0 until arr.length()).mapNotNull { i -> val o=arr.optJSONObject(i)?:return@mapNotNull null;val id=o.optInt("id");if(id<1)null else {val p=o.optJSONObject("price");Game(id,o.optString("name"),o.optString("large_capsule_image",o.optString("tiny_image")),p?.optString("final_formatted")?:"See price",p?.optString("currency")?:"")} }
 }
 fun details(id:Int,cc:String):Game? {
  val root=JSONObject(request("https://store.steampowered.com/api/appdetails/?appids="+id+"&cc="+cc+"&l=en"));val d=root.optJSONObject(id.toString())?.optJSONObject("data")?:return null;val p=d.optJSONObject("price_overview")
  return Game(id,d.optString("name"),d.optString("header_image"),p?.optString("final_formatted")?:"Free / unavailable",p?.optString("currency")?:"")
 }
}
class PriceWorker(ctx:Context,params:WorkerParameters):CoroutineWorker(ctx,params){
 override suspend fun doWork():Result=withContext(Dispatchers.IO){
  try {
   val p=applicationContext.getSharedPreferences("steamradar",0);val arr=JSONArray(p.getString("watchlist","[]"))
   for(i in 0 until arr.length()){val w=arr.getJSONObject(i);val g=Steam.details(w.getInt("id"),w.getString("cc"))?:continue;val price=Regex("[0-9]+(?:[.,][0-9]{1,2})?").find(g.price)?.value?.replace(",",".")?.toDoubleOrNull();val target=w.optDouble("target",Double.MAX_VALUE)
    if(price!=null&&price<=target){val nm=applicationContext.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager;if(Build.VERSION.SDK_INT>=26)nm.createNotificationChannel(NotificationChannel("steam_prices","Steam price alerts",NotificationManager.IMPORTANCE_DEFAULT));val n=NotificationCompat.Builder(applicationContext,"steam_prices").setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle(g.name).setContentText("Price reached target: "+g.price).setAutoCancel(true).build();nm.notify(g.id,n)}
   };Result.success()
  }catch(_:Exception){Result.retry()}
 }
}
class MainActivity:ComponentActivity(){
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  if(Build.VERSION.SDK_INT>=33&&ContextCompat.checkSelfPermission(this,Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)registerForActivityResult(ActivityResultContracts.RequestPermission()){}.launch(Manifest.permission.POST_NOTIFICATIONS)
  // Background scheduling must never prevent the main screen from opening.
  setContent { Radar() }
  try {
   WorkManager.getInstance(applicationContext).enqueueUniquePeriodicWork(
    "steam-price-watch",
    ExistingPeriodicWorkPolicy.UPDATE,
    PeriodicWorkRequestBuilder<PriceWorker>(15, TimeUnit.MINUTES).build()
   )
  } catch (_: Exception) {
   android.util.Log.e("SteamRadar", "Price monitoring could not be scheduled")
  }
 }
}
private val bg=Color(0xFF080D19);private val panel=Color(0xFF111C30);private val blue=Color(0xFF58A6FF);private val muted=Color(0xFF91A0B7)
@OptIn(ExperimentalMaterial3Api::class)
@Composable fun Radar(){
 val ctx=androidx.compose.ui.platform.LocalContext.current;val prefs=remember{ctx.getSharedPreferences("steamradar",0)};val scope=rememberCoroutineScope()
 var cc by remember{mutableStateOf((prefs.getString("cc","us") ?: "us").takeIf { value -> regions.any { it.code == value } } ?: "us")};var tab by remember{mutableIntStateOf(0)};var query by remember{mutableStateOf("")};var games by remember{mutableStateOf(emptyList<Game>())};var loading by remember{mutableStateOf(false)};var error by remember{mutableStateOf("")};var menu by remember{mutableStateOf(false)};var chosen by remember{mutableStateOf<Game?>(null)};var target by remember{mutableStateOf("")};var watches by remember{mutableStateOf(JSONArray(prefs.getString("watchlist","[]")))}
 val region=regions.firstOrNull{it.code==cc} ?: regions.first()
 fun load(term:String=query){scope.launch{loading=true;error="";try{games=withContext(Dispatchers.IO){if(term.isNotBlank())Steam.search(term,cc) else Steam.top(cc)}}catch(e:Exception){error=e.message?:"Unable to reach Steam"}finally{loading=false}}}
 LaunchedEffect(tab,cc){if(tab!=1)load("")}
 MaterialTheme(colorScheme=darkColorScheme(primary=blue,background=bg,surface=panel,onBackground=Color.White,onSurface=Color.White)){
  Scaffold(containerColor=bg,bottomBar={NavigationBar(containerColor=panel){NavigationBarItem(tab==0,{tab=0},icon={Icon(Icons.Default.Explore,null)},label={Text("Discover")});NavigationBarItem(tab==1,{tab=1},icon={Icon(Icons.Default.Notifications,null)},label={Text("Price Watch")});NavigationBarItem(tab==2,{tab=2},icon={Icon(Icons.Default.EmojiEvents,null)},label={Text("Top 50")})}}){pad->
   Column(Modifier.fillMaxSize().padding(pad).padding(horizontal=16.dp)){
    Row(Modifier.fillMaxWidth().padding(vertical=12.dp),verticalAlignment=Alignment.CenterVertically){Text("STEAM RADAR",color=blue,fontWeight=FontWeight.Bold);Spacer(Modifier.weight(1f));Box{OutlinedButton(onClick={menu=true}){Text(region.name+" · "+region.currency);Icon(Icons.Default.ArrowDropDown,null)};DropdownMenu(menu,{menu=false},modifier=Modifier.heightIn(max=440.dp)){regions.forEach{r->DropdownMenuItem(text={Text(r.name+" · "+r.currency)},onClick={cc=r.code;prefs.edit().putString("cc",cc).apply();menu=false})}}};IconButton(onClick={ {load()} }){Icon(Icons.Default.Refresh,null)}}
    Text(when(tab){0->"Discover your next game";1->"Your price watchlist";else->"Steam Top Sellers"},style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.Bold)
    Text("Live Steam Store prices · No backend required",color=muted,modifier=Modifier.padding(top=5.dp,bottom=14.dp))
    if(tab!=1) OutlinedTextField(query,{query=it},modifier=Modifier.fillMaxWidth(),placeholder={Text("Search games…")},leadingIcon={Icon(Icons.Default.Search,null)},singleLine=true,trailingIcon={IconButton(onClick={load(query)}){Icon(Icons.Default.Search,null)}})
    if(tab!=1) Spacer(Modifier.height(12.dp))
    if(loading)LinearProgressIndicator(Modifier.fillMaxWidth())
    if(error.isNotBlank())Text("Steam connection error: "+error,color=Color(0xFFFF9DAA),modifier=Modifier.padding(10.dp))
    if(tab==1) LazyColumn(verticalArrangement=Arrangement.spacedBy(8.dp)){
     items((0 until watches.length()).toList()){i->val w=watches.getJSONObject(i);Card(colors=CardDefaults.cardColors(containerColor=panel),modifier=Modifier.fillMaxWidth()){Row(Modifier.padding(14.dp),verticalAlignment=Alignment.CenterVertically){Column(Modifier.weight(1f)){Text(w.optString("name"),fontWeight=FontWeight.SemiBold);Text("Target: "+w.optString("target")+" "+w.optString("currency"),color=blue);Text("Region: "+w.optString("cc").uppercase(),color=muted)};IconButton(onClick={val next=JSONArray();for(j in 0 until watches.length())if(j!=i)next.put(watches.getJSONObject(j));watches=next;prefs.edit().putString("watchlist",next.toString()).apply()}){Icon(Icons.Default.Delete,null)}}}}
     if(watches.length()==0)item{Text("No price alerts yet. Search for a game and add one.",color=muted,modifier=Modifier.padding(20.dp))}
    }else LazyColumn(verticalArrangement=Arrangement.spacedBy(9.dp),contentPadding=PaddingValues(bottom=20.dp)){
     items(games,key={it.id}){g->Card(colors=CardDefaults.cardColors(containerColor=panel),shape=RoundedCornerShape(15.dp),modifier=Modifier.fillMaxWidth().clickable{chosen=g;target=""}){Row(Modifier.padding(15.dp),verticalAlignment=Alignment.CenterVertically){Column(Modifier.weight(1f)){Text(g.name,fontWeight=FontWeight.SemiBold);Text(g.price+" "+g.currency,color=blue,modifier=Modifier.padding(top=5.dp))};Icon(Icons.Default.AddAlert,null,tint=blue)}}}
     if(!loading&&games.isEmpty()&&error.isBlank())item{Text("No games returned by Steam. Try refresh or search.",color=muted,modifier=Modifier.padding(20.dp))}
    }
   }
   if(chosen!=null)AlertDialog(onDismissRequest={chosen=null},title={Text("Add price alert")},text={Column{Text(chosen!!.name);OutlinedTextField(target,{target=it},label={Text("Target price ("+region.currency+")")},singleLine=true)}},confirmButton={TextButton(onClick={val value=target.toDoubleOrNull();if(value!=null){val next=JSONArray(prefs.getString("watchlist","[]"));next.put(JSONObject().put("id",chosen!!.id).put("name",chosen!!.name).put("cc",cc).put("target",value).put("currency",region.currency));prefs.edit().putString("watchlist",next.toString()).apply();watches=next;chosen=null}}){Text("Save")}},dismissButton={TextButton(onClick={chosen=null}){Text("Cancel")}})
  }
 }
}
